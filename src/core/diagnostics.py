"""Persistent diagnostic trace anchors and time-series analytics store (read-only observer).

Stored in a dedicated SQLite database (``<DND_DATA_DIR>/diagnostics.db`` by default,
overridable via ``DND_DIAGNOSTICS_DB``) so diagnostic writes never contend with
or bloat the canonical storyline database (``dnd_state.db``) or ``kgk.db``.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_MAX_TRACES = 250
_MAX_ANCHORS_PER_TRACE = 40
_DB_MAX_TRACES = 1000
_DB_MAX_LLM_CALLS = 2000
_SECRET_KEYS = frozenset({"api_key", "authorization", "token", "secret", "password", "x-dnd-token"})


def resolve_diagnostics_db_path() -> Path:
    override = (os.getenv("DND_DIAGNOSTICS_DB") or "").strip()
    if override:
        return Path(override)
    from .database import resolve_data_dir

    return resolve_data_dir() / "diagnostics.db"


def _scrub(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    out: dict[str, Any] = {}
    for k, v in data.items():
        if str(k).lower() in _SECRET_KEYS:
            out[k] = "[redacted]"
        elif isinstance(v, str) and len(v) > 800:
            out[k] = v[:800] + "…"
        else:
            out[k] = v
    return out


def _bucket_label(epoch_s: float, bucket: str) -> str:
    dt = datetime.fromtimestamp(epoch_s, tz=timezone.utc)
    if bucket == "day":
        return dt.strftime("%Y-%m-%d")
    return dt.strftime("%Y-%m-%d %H:00")


def _window_cutoff(window: str) -> float:
    now = time.time()
    if window == "24h":
        return now - 86400
    if window == "7d":
        return now - 7 * 86400
    if window == "30d":
        return now - 30 * 86400
    return 0.0


class DiagnosticTraceStore:
    """Thread-safe trace store backed by a dedicated SQLite diagnostics DB."""

    def __init__(self, *, max_traces: int = _MAX_TRACES, db_path: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._traces: deque[dict[str, Any]] = deque(maxlen=max_traces)
        self._by_id: dict[str, dict[str, Any]] = {}
        self._db_path = db_path
        self._initialized = None

    def _connect(self) -> sqlite3.Connection:
        path = self._db_path if self._db_path is not None else resolve_diagnostics_db_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=2.0)
        conn.row_factory = sqlite3.Row
        if self._initialized != path:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS diagnostic_traces (
                    trace_id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    label TEXT NOT NULL,
                    campaign_id TEXT DEFAULT '',
                    world_id TEXT DEFAULT '',
                    started_at REAL NOT NULL,
                    ended_at REAL,
                    duration_ms REAL,
                    status TEXT NOT NULL,
                    finish_reason TEXT,
                    truncated INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    anchors_json TEXT NOT NULL DEFAULT '[]'
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_diag_traces_started ON diagnostic_traces(started_at DESC)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS diagnostic_llm_calls (
                    call_id TEXT PRIMARY KEY,
                    ts_epoch REAL NOT NULL,
                    ts TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    model TEXT NOT NULL,
                    finish_reason TEXT,
                    max_tokens INTEGER,
                    truncated INTEGER NOT NULL DEFAULT 0,
                    prompt_tokens INTEGER,
                    completion_tokens INTEGER,
                    total_tokens INTEGER,
                    duration_ms REAL,
                    ttft_ms REAL,
                    ok INTEGER NOT NULL DEFAULT 0,
                    error_type TEXT,
                    error TEXT,
                    streaming INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_diag_llm_ts ON diagnostic_llm_calls(ts_epoch DESC)"
            )
            conn.commit()
            self._initialized = path
        return conn

    def _persist_trace(self, trace: dict[str, Any]) -> None:
        if self._db_path is None and os.getenv("DND_DIAGNOSTICS_DISABLE_DB") == "1":
            return
        try:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO diagnostic_traces (
                        trace_id, kind, label, campaign_id, world_id,
                        started_at, ended_at, duration_ms, status,
                        finish_reason, truncated, error, metadata_json, anchors_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        trace["trace_id"],
                        trace["kind"],
                        trace["label"],
                        trace.get("campaign_id", ""),
                        trace.get("world_id", ""),
                        trace["started_at"],
                        trace.get("ended_at"),
                        trace.get("duration_ms"),
                        trace["status"],
                        trace.get("finish_reason"),
                        1 if trace.get("truncated") else 0,
                        trace.get("error"),
                        json.dumps(trace.get("metadata") or {}),
                        json.dumps(trace.get("anchors") or []),
                    ),
                )
                # Bounded retention
                conn.execute(
                    """
                    DELETE FROM diagnostic_traces WHERE trace_id NOT IN (
                        SELECT trace_id FROM diagnostic_traces ORDER BY started_at DESC LIMIT ?
                    )
                    """,
                    (_DB_MAX_TRACES,),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            # Diagnostics must never crash gameplay turns
            pass

    def record_llm_call(self, entry: dict[str, Any]) -> None:
        """Persist one LLM call record into ``diagnostics.db``."""
        if self._db_path is None and os.getenv("DND_DIAGNOSTICS_DISABLE_DB") == "1":
            return
        try:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO diagnostic_llm_calls (
                        call_id, ts_epoch, ts, task_type, model,
                        finish_reason, max_tokens, truncated,
                        prompt_tokens, completion_tokens, total_tokens,
                        duration_ms, ttft_ms, ok, error_type, error, streaming
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(entry.get("id") or uuid.uuid4().hex[:8]),
                        time.time(),
                        str(entry.get("ts") or datetime.now(timezone.utc).isoformat(timespec="seconds")),
                        str(entry.get("task_type") or ""),
                        str(entry.get("model") or ""),
                        entry.get("finish_reason"),
                        entry.get("max_tokens"),
                        1 if entry.get("truncated") else 0,
                        entry.get("prompt_tokens"),
                        entry.get("completion_tokens"),
                        entry.get("total_tokens"),
                        entry.get("duration_ms"),
                        entry.get("ttft_ms"),
                        1 if entry.get("ok") else 0,
                        entry.get("error_type"),
                        entry.get("error"),
                        1 if entry.get("streaming") else 0,
                    ),
                )
                conn.execute(
                    """
                    DELETE FROM diagnostic_llm_calls WHERE call_id NOT IN (
                        SELECT call_id FROM diagnostic_llm_calls ORDER BY ts_epoch DESC LIMIT ?
                    )
                    """,
                    (_DB_MAX_LLM_CALLS,),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass

    def load_persisted_traces(self, *, limit: int = 60, since_epoch: float = 0.0) -> list[dict[str, Any]]:
        try:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM diagnostic_traces
                    WHERE started_at >= ?
                    ORDER BY started_at DESC
                    LIMIT ?
                    """,
                    (since_epoch, max(1, min(limit, _DB_MAX_TRACES))),
                ).fetchall()
                out: list[dict[str, Any]] = []
                for r in rows:
                    out.append(
                        {
                            "trace_id": r["trace_id"],
                            "kind": r["kind"],
                            "label": r["label"],
                            "campaign_id": r["campaign_id"],
                            "world_id": r["world_id"],
                            "started_at": r["started_at"],
                            "ended_at": r["ended_at"],
                            "duration_ms": r["duration_ms"],
                            "status": r["status"],
                            "finish_reason": r["finish_reason"],
                            "truncated": bool(r["truncated"]),
                            "error": r["error"],
                            "metadata": json.loads(r["metadata_json"] or "{}"),
                            "anchors": json.loads(r["anchors_json"] or "[]"),
                        }
                    )
                return out
            finally:
                conn.close()
        except Exception:
            return []

    def load_persisted_llm_calls(self, *, limit: int = 60, since_epoch: float = 0.0) -> list[dict[str, Any]]:
        try:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM diagnostic_llm_calls
                    WHERE ts_epoch >= ?
                    ORDER BY ts_epoch DESC
                    LIMIT ?
                    """,
                    (since_epoch, max(1, min(limit, _DB_MAX_LLM_CALLS))),
                ).fetchall()
                return [
                    {
                        "id": r["call_id"],
                        "ts_epoch": r["ts_epoch"],
                        "ts": r["ts"],
                        "task_type": r["task_type"],
                        "model": r["model"],
                        "finish_reason": r["finish_reason"],
                        "max_tokens": r["max_tokens"],
                        "truncated": bool(r["truncated"]),
                        "prompt_tokens": r["prompt_tokens"],
                        "completion_tokens": r["completion_tokens"],
                        "total_tokens": r["total_tokens"],
                        "duration_ms": r["duration_ms"],
                        "ttft_ms": r["ttft_ms"],
                        "ok": bool(r["ok"]),
                        "error_type": r["error_type"],
                        "error": r["error"],
                        "streaming": bool(r["streaming"]),
                    }
                    for r in rows
                ]
            finally:
                conn.close()
        except Exception:
            return []

    def start_trace(
        self,
        *,
        kind: str,
        label: str,
        campaign_id: str = "",
        world_id: str = "",
        trace_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        tid = trace_id or f"TRC-{uuid.uuid4().hex[:8].upper()}"
        now = time.time()
        trace: dict[str, Any] = {
            "trace_id": tid,
            "kind": kind,
            "label": (label or kind)[:120],
            "campaign_id": campaign_id,
            "world_id": world_id,
            "started_at": now,
            "ended_at": None,
            "duration_ms": None,
            "status": "running",
            "finish_reason": None,
            "truncated": False,
            "error": None,
            "metadata": _scrub(metadata),
            "anchors": [],
        }
        with self._lock:
            if len(self._traces) >= self._traces.maxlen:  # type: ignore[operator]
                oldest = self._traces[0]
                self._by_id.pop(oldest["trace_id"], None)
            self._traces.append(trace)
            self._by_id[tid] = trace
        return tid

    def pin(
        self,
        trace_id: str,
        anchor: str,
        *,
        status: str = "ok",
        duration_ms: float | None = None,
        detail: dict[str, Any] | None = None,
        reason: str = "",
    ) -> None:
        """Attach a diagnostic anchor to an existing trace."""
        now = time.time()
        entry = {
            "anchor": anchor,
            "status": status,
            "ts": now,
            "duration_ms": round(duration_ms, 1) if duration_ms is not None else None,
            "reason": (reason or "")[:300],
            "detail": _scrub(detail),
        }
        with self._lock:
            trace = self._by_id.get(trace_id)
            if trace is None:
                return
            if len(trace["anchors"]) < _MAX_ANCHORS_PER_TRACE:
                trace["anchors"].append(entry)
            if status in ("failed", "error"):
                trace["status"] = "failed"
                if reason and not trace["error"]:
                    trace["error"] = reason[:400]
            if status == "truncated" or (detail and detail.get("truncated")):
                trace["truncated"] = True
            if detail and detail.get("finish_reason"):
                trace["finish_reason"] = str(detail["finish_reason"])

    def finish_trace(
        self,
        trace_id: str,
        *,
        status: str = "ok",
        finish_reason: str | None = None,
        error: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        now = time.time()
        snapshot: dict[str, Any] | None = None
        with self._lock:
            trace = self._by_id.get(trace_id)
            if trace is None:
                return
            trace["ended_at"] = now
            trace["duration_ms"] = round((now - trace["started_at"]) * 1000.0, 1)
            if trace["status"] == "running" or status in ("failed", "error", "truncated"):
                trace["status"] = status
            if finish_reason is not None:
                trace["finish_reason"] = finish_reason
                if finish_reason == "length":
                    trace["truncated"] = True
            if error:
                trace["error"] = error[:400]
            if metadata:
                trace["metadata"].update(_scrub(metadata))
            snapshot = dict(trace, anchors=list(trace["anchors"]), metadata=dict(trace["metadata"]))
        if snapshot is not None:
            self._persist_trace(snapshot)

    def record_quick(
        self,
        *,
        kind: str,
        label: str,
        anchor: str,
        status: str = "ok",
        duration_ms: float | None = None,
        campaign_id: str = "",
        world_id: str = "",
        detail: dict[str, Any] | None = None,
        reason: str = "",
    ) -> str:
        tid = self.start_trace(kind=kind, label=label, campaign_id=campaign_id, world_id=world_id)
        self.pin(tid, anchor, status=status, duration_ms=duration_ms, detail=detail, reason=reason)
        self.finish_trace(
            tid,
            status="failed" if status in ("failed", "error") else status,
            finish_reason=str(detail.get("finish_reason")) if detail and detail.get("finish_reason") else None,
            error=reason if status in ("failed", "error") else None,
        )
        return tid

    def architecture_traces(self, *, campaign_id: str, world_id: str, limit: int = 40) -> list[dict[str, Any]]:
        # Filter before slicing so busy worlds cannot hide another world's history.
        persisted = self.load_persisted_traces(limit=_DB_MAX_TRACES)
        with self._lock:
            memory = [dict(t, anchors=list(t["anchors"]), metadata=dict(t["metadata"])) for t in self._traces]
        by_id = {t["trace_id"]: t for t in persisted if t["kind"] == "architecture_path"}
        # Include in-progress traces from this process; persisted rows take precedence otherwise.
        for t in memory:
            if t["kind"] == "architecture_path" and (t.get("ended_at") is None or t["trace_id"] not in by_id):
                by_id[t["trace_id"]] = dict(t, anchors=list(t["anchors"]), metadata=dict(t["metadata"]))
        rows = [t for t in by_id.values() if t.get("campaign_id") == campaign_id and t.get("world_id") == world_id]
        return sorted(rows, key=lambda t: t["started_at"], reverse=True)[:max(1, min(limit, 100))]

    def list_traces(self, *, limit: int = 60) -> list[dict[str, Any]]:
        persisted = self.load_persisted_traces(limit=_DB_MAX_TRACES)
        if persisted:
            return [t for t in persisted if t["kind"] != "architecture_path"][:limit]
        with self._lock:
            items = [t for t in self._traces if t["kind"] != "architecture_path"][-max(1, min(limit, _MAX_TRACES)):]
        items.reverse()
        return [dict(t, anchors=list(t["anchors"]), metadata=dict(t["metadata"])) for t in items]

    def clear(self) -> int:
        with self._lock:
            n = len(self._traces)
            self._traces.clear()
            self._by_id.clear()
        try:
            conn = self._connect()
            try:
                cur1 = conn.execute("DELETE FROM diagnostic_traces")
                cur2 = conn.execute("DELETE FROM diagnostic_llm_calls")
                conn.commit()
                return max(n, (cur1.rowcount or 0) + (cur2.rowcount or 0))
            finally:
                conn.close()
        except Exception:
            return n

    def analytics_snapshot(
        self,
        llm_calls: list[dict[str, Any]] | None = None,
        *,
        window: str = "7d",
        bucket: str = "hour",
        campaign_id: str | None = None,
        world_id: str | None = None,
    ) -> dict[str, Any]:
        """Compute realtime rollups AND bucketed statistics over time from persisted history."""
        since = _window_cutoff(window)
        eff_bucket = "day" if bucket == "day" else "hour"

        traces = self.load_persisted_traces(limit=_DB_MAX_TRACES, since_epoch=since)
        if not traces:
            with self._lock:
                traces = [t for t in self._traces if t.get("started_at", 0) >= since]
        else:
            traces.reverse()  # chronological order for charts

        traces = [t for t in traces if t["kind"] != "architecture_path"]
        persisted_calls = self.load_persisted_llm_calls(limit=_DB_MAX_LLM_CALLS, since_epoch=since)
        calls = list(reversed(persisted_calls)) if persisted_calls else list(llm_calls or [])

        status_counts: Counter[str] = Counter()
        finish_counts: Counter[str] = Counter()
        anchor_durations: dict[str, list[float]] = {}
        gov_totals = {
            "committed": 0,
            "rejected": 0,
            "deferred": 0,
            "shadow_logged": 0,
            "projected": 0,
        }
        cognition = {"dispatches": 0, "enqueued": 0, "selected": 0, "actor_proposals_committed": 0,
                     "domain_proposals_committed": 0, "subjective_claims_added": 0, "omniscient_exposures": 0,
                     "deterministic_decisions": 0, "model_decisions": 0, "new_evidence_samples": 0}
        pressures: list[float] = []
        tiers: Counter[str] = Counter()
        actor_history: dict[str, list[dict[str, Any]]] = {}
        world_ticks = {"ticks": 0, "minutes": 0, "actors_processed": 0, "events_resolved": 0,
                       "factions_progressed": 0, "clocks_resolved": 0, "quests_expired": 0,
                       "governed_actor_commits": 0, "governed_faction_progress": 0, "governed_faction_pauses": 0, "governed_faction_launches": 0}
        latency_series: list[dict[str, Any]] = []
        time_buckets: dict[str, dict[str, Any]] = {}

        def _ensure_bucket(key: str) -> dict[str, Any]:
            b = time_buckets.get(key)
            if b is None:
                b = {
                    "bucket": key,
                    "traces": 0,
                    "failed": 0,
                    "truncated": 0,
                    "durations": [],
                    "llm_calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "gov_committed": 0,
                    "gov_rejected": 0,
                    "gov_projected": 0,
                }
                time_buckets[key] = b
            return b

        for t in traces:
            scope_matches = (campaign_id is None or t.get("campaign_id") == campaign_id) and (world_id is None or t.get("world_id") == world_id)
            status_counts[str(t.get("status") or "unknown")] += 1
            b = _ensure_bucket(_bucket_label(float(t.get("started_at") or time.time()), eff_bucket))
            b["traces"] += 1
            if t.get("status") == "failed":
                b["failed"] += 1
            if t.get("truncated"):
                b["truncated"] += 1
            if t.get("duration_ms") is not None:
                b["durations"].append(float(t["duration_ms"]))
                latency_series.append(
                    {
                        "id": t["trace_id"],
                        "label": t["label"][:24],
                        "kind": t["kind"],
                        "duration_ms": t["duration_ms"],
                        "status": t["status"],
                        "truncated": bool(t.get("truncated")),
                    }
                )
            for a in t.get("anchors", []):
                if a.get("duration_ms") is not None:
                    anchor_durations.setdefault(a["anchor"], []).append(float(a["duration_ms"]))
                det = a.get("detail") or {}
                if a["anchor"] == "governance_dispatch":
                    c_val = int(det.get("proposals_committed") or 0)
                    r_val = int(det.get("proposals_rejected") or 0)
                    d_val = int(det.get("deferred") or 0)
                    s_val = len(det.get("shadow_logged") or []) if isinstance(det.get("shadow_logged"), list) else int(det.get("shadow_logged") or 0)
                    p_val = int(det.get("projected") or 0)
                    gov_totals["committed"] += c_val
                    gov_totals["rejected"] += r_val
                    gov_totals["deferred"] += d_val
                    gov_totals["shadow_logged"] += s_val
                    gov_totals["projected"] += p_val
                    b["gov_committed"] += c_val
                    b["gov_rejected"] += r_val
                    b["gov_projected"] += p_val
                    if scope_matches:
                        for decision in det.get("policy_comparisons") or []:
                            if decision.get("outcome") != "committed":
                                continue
                            if decision.get("role") == "actor":
                                world_ticks["governed_actor_commits"] += 1
                            elif decision.get("role") == "faction":
                                key = {"advance":"governed_faction_progress", "pause":"governed_faction_pauses", "launch":"governed_faction_launches"}.get(decision.get("governed"))
                                if key:
                                    world_ticks[key] += 1
                    metrics = det.get("cognition_metrics")
                    if isinstance(metrics, dict) and scope_matches:
                        cognition["dispatches"] += 1
                        for name in ("enqueued", "selected", "actor_proposals_committed", "domain_proposals_committed",
                                     "subjective_claims_added", "omniscient_exposures"):
                            cognition[name] += int(det.get(name) or 0)
                        for path in ("deterministic", "model"):
                            cognition[f"{path}_decisions"] += int((metrics.get("reasoning_counts") or {}).get(path) or 0)
                        for sample in metrics.get("pressure_samples") or []:
                            pressures.append(float(sample["pressure"]))
                            tiers[str(sample["tier"])] += 1
                            cognition["new_evidence_samples"] += int(bool(sample.get("new_evidence")))
                            actor_history.setdefault(str(sample.get("actor_id") or "unknown"), []).append({
                                **sample, "timestamp": t.get("started_at"), "trace_id": t.get("trace_id"),
                                "world_time": det.get("world_time"), "branch_generation": det.get("branch_generation"),
                            })
                elif a["anchor"] == "world_tick" and scope_matches:
                    world_ticks["ticks"] += 1
                    world_ticks["minutes"] += int(det.get("delta_minutes") or 0)
                    world_ticks["actors_processed"] += int(det.get("actors_processed") or 0)
                    for name in ("events_resolved", "factions_progressed", "clocks_resolved", "quests_expired"):
                        world_ticks[name] += len(det.get(name) or [])

        truncated_calls = 0
        failed_calls = 0
        total_prompt_tokens = 0
        total_completion_tokens = 0
        model_groups: dict[tuple[str, str], dict[str, Any]] = {}
        for c in calls:
            fr = c.get("finish_reason") or ("error" if c.get("error") else "unknown")
            finish_counts[str(fr)] += 1
            if c.get("truncated"):
                truncated_calls += 1
            if not c.get("ok"):
                failed_calls += 1
            b = _ensure_bucket(_bucket_label(float(c.get("ts_epoch") or time.time()), eff_bucket))
            b["llm_calls"] += 1
            if c.get("truncated"):
                b["truncated"] += 1
            if not c.get("ok"):
                b["failed"] += 1
            pt = int(c.get("prompt_tokens") or 0)
            ct = int(c.get("completion_tokens") or 0)
            b["prompt_tokens"] += pt
            b["completion_tokens"] += ct
            total_prompt_tokens += pt
            total_completion_tokens += ct
            key = (str(c.get("task_type") or "unknown"), str(c.get("model") or "unknown"))
            group = model_groups.setdefault(key, {"task": key[0], "model": key[1], "calls": 0,
                                                  "errors": 0, "truncated": 0, "prompt_tokens": 0,
                                                  "completion_tokens": 0, "unknown_usage": 0, "durations": []})
            group["calls"] += 1
            group["errors"] += int(not c.get("ok"))
            group["truncated"] += int(bool(c.get("truncated")))
            group["prompt_tokens"] += pt
            group["completion_tokens"] += ct
            group["unknown_usage"] += int(c.get("prompt_tokens") is None or c.get("completion_tokens") is None)
            if c.get("duration_ms") is not None:
                group["durations"].append(float(c["duration_ms"]))

        model_breakdown = []
        for group in model_groups.values():
            durations = sorted(group.pop("durations"))
            model_breakdown.append({**group, "avg_ms": round(sum(durations) / len(durations), 1) if durations else None,
                                    "p95_ms": round(durations[max(0, (95 * len(durations) + 99) // 100 - 1)], 1) if durations else None})

        time_series = []
        for key in sorted(time_buckets.keys()):
            b = time_buckets[key]
            durs = b["durations"]
            time_series.append(
                {
                    "bucket": key,
                    "traces": b["traces"],
                    "failed": b["failed"],
                    "truncated": b["truncated"],
                    "avg_ms": round(sum(durs) / len(durs), 1) if durs else 0.0,
                    "max_ms": round(max(durs), 1) if durs else 0.0,
                    "llm_calls": b["llm_calls"],
                    "prompt_tokens": b["prompt_tokens"],
                    "completion_tokens": b["completion_tokens"],
                    "gov_committed": b["gov_committed"],
                    "gov_rejected": b["gov_rejected"],
                    "gov_projected": b["gov_projected"],
                }
            )

        stage_timings = [
            {
                "anchor": name,
                "count": len(vals),
                "avg_ms": round(sum(vals) / len(vals), 1),
                "max_ms": round(max(vals), 1),
            }
            for name, vals in sorted(anchor_durations.items())
        ]

        return {
            "window": window,
            "bucket": eff_bucket,
            "total_traces": len(traces),
            "total_llm_calls": len(calls),
            "truncated_calls": truncated_calls,
            "failed_calls": failed_calls,
            "total_prompt_tokens": total_prompt_tokens,
            "total_completion_tokens": total_completion_tokens,
            "status_counts": dict(status_counts),
            "finish_reason_counts": dict(finish_counts),
            "model_breakdown": sorted(model_breakdown, key=lambda g: (-g["calls"], g["task"], g["model"])),
            "governance_totals": gov_totals,
            "world_intelligence": {
                "cognition": {**cognition, "pressure_samples": len(pressures),
                              "pressure_avg": round(sum(pressures) / len(pressures), 3) if pressures else None,
                              "pressure_min": min(pressures) if pressures else None,
                              "pressure_max": max(pressures) if pressures else None, "tiers": dict(tiers)},
                "world_ticks": world_ticks,
                "actor_history": {key: values[-200:] for key, values in actor_history.items()},
            },
            "stage_timings": stage_timings,
            "latency_series": latency_series[-40:],
            "time_series": time_series[-90:],
        }


# Process-wide singleton observer (read-only diagnostics; never gameplay authority)
trace_store = DiagnosticTraceStore()
