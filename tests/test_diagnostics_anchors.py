"""Tests for diagnostic trace anchors and hidden realtime analytics endpoint."""

from __future__ import annotations

from core.diagnostics import DiagnosticTraceStore, trace_store


def test_trace_store_records_truncation_failures_and_analytics(tmp_path):
    store = DiagnosticTraceStore(max_traces=10, db_path=tmp_path / "unit_diag.db")
    t1 = store.start_trace(kind="dm_turn", label="Turn 1")
    store.pin(t1, "llm_stream", status="truncated", duration_ms=420.5, detail={"finish_reason": "length", "truncated": True, "max_tokens": 260})
    store.pin(t1, "governance_dispatch", status="ok", duration_ms=18.2, detail={"proposals_committed": 2, "proposals_rejected": 1, "deferred": 0, "projected": 2})
    store.finish_trace(t1, status="ok", finish_reason="length")

    t2 = store.start_trace(kind="dm_turn", label="Turn 2")
    store.pin(t2, "governance_dispatch", status="failed", duration_ms=5.0, reason="RuntimeError: boom")
    store.finish_trace(t2, status="failed", error="RuntimeError: boom")

    snap = store.analytics_snapshot(
        llm_calls=[
            {"id": "1", "task_type": "story", "duration_ms": 420, "finish_reason": "length", "truncated": True, "ok": True},
            {"id": "2", "task_type": "logic", "duration_ms": 80, "finish_reason": "stop", "truncated": False, "ok": True},
        ]
    )
    assert snap["total_traces"] == 2
    assert snap["truncated_calls"] == 1
    assert snap["finish_reason_counts"] == {"length": 1, "stop": 1}
    assert snap["governance_totals"]["committed"] == 2
    assert snap["governance_totals"]["rejected"] == 1
    assert snap["governance_totals"]["projected"] == 2
    assert len(snap["stage_timings"]) == 2


def test_world_intelligence_metrics_persist_and_aggregate(tmp_path):
    path = tmp_path / "intelligence.db"
    store = DiagnosticTraceStore(db_path=path)
    store.record_quick(kind="wait", label="World tick", anchor="world_tick", detail={
        "delta_minutes": 30, "actors_processed": 2, "events_resolved": ["one"],
        "factions_progressed": ["a", "b"], "clocks_resolved": [], "quests_expired": [],
    })
    store.record_quick(kind="wait", label="Governance", anchor="governance_dispatch", detail={
        "selected": 2, "enqueued": 3, "actor_proposals_committed": 1,
        "cognition_metrics": {"pressure_samples": [
            {"pressure": 0.2, "tier": "dormant", "new_evidence": False},
            {"pressure": 0.8, "tier": "prominent", "new_evidence": True},
        ], "reasoning_counts": {"deterministic": 1, "model": 0}},
    })
    result = DiagnosticTraceStore(db_path=path).analytics_snapshot()["world_intelligence"]
    assert result["world_ticks"]["minutes"] == 30
    assert result["world_ticks"]["events_resolved"] == 1
    assert result["world_ticks"]["factions_progressed"] == 2
    assert result["cognition"]["pressure_avg"] == 0.5
    assert result["cognition"]["tiers"] == {"dormant": 1, "prominent": 1}
    assert result["cognition"]["deterministic_decisions"] == 1
    assert result["cognition"]["model_decisions"] == 0
    assert result["cognition"]["new_evidence_samples"] == 1
    assert len(result["actor_history"]["unknown"]) == 2
    assert DiagnosticTraceStore(db_path=path).analytics_snapshot(campaign_id="different")["world_intelligence"]["actor_history"] == {}


def test_diagnostics_analytics_endpoint_and_invite_guard(isolated_client, monkeypatch, tmp_path):
    monkeypatch.setenv("DND_DIAGNOSTICS_DB", str(tmp_path / "api_diag.db"))
    trace_store.clear()
    client = isolated_client

    # Gameplay action emits a governance trace anchor without leaking internals to the player
    w = client.post("/api/v2/world/wait", json={"minutes": 15, "action_id": "wait-diag-1"})
    assert w.status_code == 200
    assert set(w.json()["governance"].keys()) == {"enabled", "mode", "revision", "postcommit_pending"}
    assert isinstance(w.json()["governance"]["postcommit_pending"], bool)

    # Hidden analytics endpoint exposes full trace, anchors, and rollups
    diag = client.get("/api/v2/diagnostics/analytics")
    assert diag.status_code == 200
    body = diag.json()
    assert body["analytics"]["total_traces"] >= 1
    assert body["traces"][0]["anchors"][0]["anchor"] == "governance_dispatch"
    assert body["analytics"]["world_intelligence"]["world_ticks"]["minutes"] == 15
    assert body["analytics"]["world_intelligence"]["cognition"]["dispatches"] >= 1
    duplicate = client.post("/api/v2/world/wait", json={"minutes": 15, "action_id": "wait-diag-1"})
    assert duplicate.status_code == 200
    assert client.get("/api/v2/diagnostics/analytics").json()["analytics"]["world_intelligence"]["world_ticks"]["minutes"] == 15
    assert "governance" in body

    # Remote/tunneled requests still require DND_INVITE_TOKEN; direct localhost is allowed
    monkeypatch.setenv("DND_INVITE_TOKEN", "diag-secret")
    assert client.get("/api/v2/diagnostics/analytics", headers={"CF-Connecting-IP": "203.0.113.5"}).status_code == 401
    ok = client.get(
        "/api/v2/diagnostics/analytics",
        headers={"CF-Connecting-IP": "203.0.113.5", "X-DND-Token": "diag-secret"},
    )
    assert ok.status_code == 200
    assert "time_series" in ok.json()["analytics"]
    assert "diagnostics_db" in ok.json()


def test_diagnostics_persists_across_restarts_with_time_series(tmp_path):
    db_file = tmp_path / "diagnostics.db"
    s1 = DiagnosticTraceStore(db_path=db_file)
    tid = s1.start_trace(kind="dm_turn", label="Persisted Turn")
    s1.pin(tid, "governance_dispatch", status="ok", duration_ms=12.5, detail={"proposals_committed": 3, "proposals_rejected": 1, "projected": 2})
    s1.finish_trace(tid, status="ok", finish_reason="stop")
    s1.record_llm_call({
        "id": "call-1",
        "task_type": "story",
        "model": "test-model",
        "finish_reason": "length",
        "truncated": True,
        "prompt_tokens": 120,
        "completion_tokens": 260,
        "duration_ms": 500,
        "ok": True,
    })

    # Reopen from disk in a brand-new instance (simulates server restart)
    s2 = DiagnosticTraceStore(db_path=db_file)
    traces = s2.list_traces(limit=10)
    assert len(traces) == 1
    assert traces[0]["trace_id"] == tid

    calls = s2.load_persisted_llm_calls(limit=10)
    assert len(calls) == 1
    assert calls[0]["finish_reason"] == "length"
    assert calls[0]["truncated"] is True

    snap = s2.analytics_snapshot(window="24h", bucket="day")
    assert snap["total_traces"] == 1
    assert snap["total_llm_calls"] == 1
    assert snap["total_prompt_tokens"] == 120
    assert snap["total_completion_tokens"] == 260
    assert len(snap["time_series"]) == 1
    assert snap["time_series"][0]["gov_committed"] == 3
    assert snap["time_series"][0]["truncated"] == 1
    assert snap["model_breakdown"][0]["model"] == "test-model"
    assert snap["model_breakdown"][0]["p95_ms"] == 500
    assert snap["model_breakdown"][0]["truncated"] == 1


def test_diagnostics_system_endpoint_returns_dbs_agents_runtime_routes(isolated_client, monkeypatch, tmp_path):
    monkeypatch.setenv("DND_DIAGNOSTICS_DB", str(tmp_path / "sys_diag.db"))
    client = isolated_client

    res = client.get("/api/v2/diagnostics/system")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert set(body["databases"].keys()) == {"state_db", "kgk_db", "diagnostics_db"}
    assert "runtime" in body and body["runtime"]["route_count"] >= 10
    assert "agents" in body and "switches" in body["agents"]
    assert "api_routes" in body and len(body["api_routes"]) >= 10
    assert "services" in body
    assert body["world_observer"]["layout"] == "topology_only"
    assert {"locations", "routes", "resolved_events", "pending_events", "quests", "factions", "clocks", "actors"} <= body["world_observer"].keys()

    assert client.get("/api/v2/kg/stats").status_code == 200
    monkeypatch.setenv("DND_INVITE_TOKEN", "sys-secret")
    assert client.get("/api/v2/diagnostics/system", headers={"X-Forwarded-For": "198.51.100.2"}).status_code == 401
    assert client.get("/api/v2/diagnostics/system", headers={"X-Forwarded-For": "198.51.100.2", "X-DND-Token": "sys-secret"}).status_code == 200
    assert client.get("/api/v2/kg/stats", headers={"X-Forwarded-For": "198.51.100.2"}).status_code == 401
