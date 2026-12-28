"""Authoritative session identity, turn transactions, pending checks, and versioned saves.

Covers P0 Foundation contracts:
- DND-002: single active (campaign_id, world_id) identity and isolated state scoping
- DND-003: turn_id idempotency, campaign revision concurrency guard, ordered turn log
- DND-004: server-owned pending checks bound to campaign/world/turn/revision/ruleset
- DND-005: versioned save format (schema_version=2) and coherent undo/reset semantics
- DND-006: explicit admitted / committed / indexed projection status tracking
"""

from __future__ import annotations

import asyncio
import copy
import re
import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from .database import CampaignState, ConversationLog

SAVE_SCHEMA_VERSION = 2
_SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_-]+")
_VALID_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")


def normalize_id(raw: str, *, field_name: str = "id") -> str:
    """Validate and normalize a campaign or world identifier."""
    cleaned = (raw or "").strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    if not _VALID_ID_RE.match(cleaned):
        raise ValueError(
            f"Invalid {field_name} '{raw}': use 1-64 alphanumeric characters, hyphens, or underscores."
        )
    return cleaned.lower()


def slug_id(raw: str) -> str:
    cleaned = _SAFE_ID_RE.sub("-", (raw or "default").strip()).strip("-").lower()
    return cleaned or "default"


class SessionRecord(BaseModel):
    campaign_id: str
    world_id: str
    label: str = ""
    revision: int = 0
    world_time: int = 0
    branch_generation: int = 0
    created_at: int = Field(default_factory=lambda: int(time.time()))
    updated_at: int = Field(default_factory=lambda: int(time.time()))
    retired_world_ids: list[str] = Field(default_factory=list)


class TurnRecord(BaseModel):
    turn_id: str
    campaign_id: str
    world_id: str
    revision: int
    status: Literal["pending", "awaiting_roll", "committed", "failed"] = "pending"
    player_id: str = "player_1"
    player_input: str = ""
    dm_reply: str = ""
    intent: str = "roleplay"
    location: str = ""
    hp: int | None = None
    max_hp: int | None = None
    damage_taken: int = 0
    player_dead: bool = False
    clocks_ticked: list[str] = Field(default_factory=list)
    check_id: str | None = None
    roll_summary: str = ""
    response_revision: int | None = None  # final revision after governed follow-up
    # DND-006: expose admitted vs committed vs indexed separately
    admitted: bool = False
    committed: bool = False
    indexed: bool = False
    projection_errors: list[str] = Field(default_factory=list)
    error: str | None = None
    ts: int = Field(default_factory=lambda: int(time.time()))


class PendingCheck(BaseModel):
    check_id: str = Field(default_factory=lambda: f"CHK-{uuid.uuid4().hex[:10].upper()}")
    campaign_id: str
    world_id: str
    turn_id: str
    revision: int
    ruleset_id: str
    core_roll: str
    label: str
    intent: str = "roleplay"
    message: str
    player_id: str = "player_1"
    modifier: int = 0
    dc: int | None = None
    difficulty: str = "medium"
    advantage: Literal["advantage", "disadvantage"] | None = None
    status: Literal["pending", "resolved", "expired"] = "pending"
    outcome: dict[str, Any] | None = None
    created_at: int = Field(default_factory=lambda: int(time.time()))
    expires_at: int = Field(default_factory=lambda: int(time.time()) + 3600)
    resolved_at: int | None = None


class CampaignLockRegistry:
    """In-process per-campaign async lock registry to serialize turn commits."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}

    def get(self, campaign_id: str, world_id: str) -> asyncio.Lock:
        key = f"{slug_id(campaign_id)}:{slug_id(world_id)}"
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock


# ── Low-level atomic SQLite key helpers ──────────────────────────────────────

def scope_prefix(campaign_id: str, world_id: str) -> str:
    return f"session::{slug_id(campaign_id)}::{slug_id(world_id)}::"


def _raw_get(db, key: str, default: Any = None) -> Any:
    row = db.query(CampaignState).filter_by(key=key).first()
    return row.value if row else default


def _raw_set_no_commit(db, key: str, value: Any) -> None:
    row = db.query(CampaignState).filter_by(key=key).first()
    if row:
        row.value = value
    else:
        db.add(CampaignState(key=key, value=value))
    # Flush within the open transaction so subsequent staged reads/writes see this row
    db.flush()


def _raw_set(db, key: str, value: Any) -> None:
    _raw_set_no_commit(db, key, value)
    db.commit()


def _raw_delete_no_commit(db, key: str) -> None:
    db.query(CampaignState).filter_by(key=key).delete()


# ── Session Registry & Identity (DND-002) ────────────────────────────────────

_REGISTRY_KEY = "session_registry"
_ACTIVE_KEY = "active_session"

# Keys that belong to a specific (campaign_id, world_id) session.
SESSION_STATE_KEYS = (
    "active_ruleset",
    "active_character",
    "player_location",
    "player_gold",
    "inventory_items",
    "dynamic_clocks",
    "dm_director_notes",
    "world_lorebook",
    "mechanic_events",
    "turn_undo_log",
    "turn_log",
    "pending_checks",
    "chat_messages",
    "world_time",
    "projection_queue",
    "discovery_state",
    "player_journal",
    "living_world",
    "merchants",
    "resolved_encounters",
    "world_blueprint",
    "artwork_registry",
    "starter_run",
    "stoneglass_progress",
    # P6-P10 governed agent state (scoped per session, never overrides live data)
    "governance_receipts",
    "governance_outbox",
    "governance_jobs",
    "governance_requests",
    "governance_working_records",
    "governance_story_threads",
    "governance_cognition",
    "governance_activities",
    "governance_jurisdiction",
    "governance_switches",
    "governance_switch_manifest",
    "hero_id",
    "world_template_snapshots",
    "world_content_instances",
    "canon_amendments",
)


def _is_default_scope(campaign_id: str, world_id: str, default_campaign: str, default_world: str) -> bool:
    return slug_id(campaign_id) == slug_id(default_campaign) and slug_id(world_id) == slug_id(default_world)


def scoped_get(
    db,
    campaign_id: str,
    world_id: str,
    key: str,
    default: Any = None,
    *,
    legacy_fallback: bool = False,
) -> Any:
    full_key = f"{scope_prefix(campaign_id, world_id)}{key}"
    row = db.query(CampaignState).filter_by(key=full_key).first()
    if row is not None:
        return row.value
    if legacy_fallback:
        legacy_row = db.query(CampaignState).filter_by(key=key).first()
        if legacy_row is not None:
            return legacy_row.value
    return default


def scoped_set(db, campaign_id: str, world_id: str, key: str, value: Any, *, commit: bool = True) -> None:
    full_key = f"{scope_prefix(campaign_id, world_id)}{key}"
    _raw_set_no_commit(db, full_key, value)
    if commit:
        db.commit()


def load_registry(db) -> dict[str, dict[str, Any]]:
    raw = _raw_get(db, _REGISTRY_KEY, {}) or {}
    return dict(raw) if isinstance(raw, dict) else {}


def save_registry(db, registry: dict[str, dict[str, Any]]) -> None:
    _raw_set(db, _REGISTRY_KEY, registry)


def session_key(campaign_id: str, world_id: str) -> str:
    return f"{slug_id(campaign_id)}:{slug_id(world_id)}"


def ensure_session_record(
    db,
    campaign_id: str,
    world_id: str,
    *,
    label: str = "",
    commit: bool = True,
) -> SessionRecord:
    cid = slug_id(campaign_id)
    wid = slug_id(world_id)
    skey = session_key(cid, wid)
    reg = load_registry(db)
    existing = reg.get(skey)
    if isinstance(existing, dict):
        rec = SessionRecord.model_validate(existing)
    else:
        rec = SessionRecord(campaign_id=cid, world_id=wid, label=label or f"{cid} / {wid}")
        reg[skey] = rec.model_dump()
        _raw_set_no_commit(db, _REGISTRY_KEY, reg)
        if commit:
            db.commit()
    return rec


def get_active_session(db, default_campaign: str, default_world: str) -> SessionRecord:
    active = _raw_get(db, _ACTIVE_KEY)
    if isinstance(active, dict) and active.get("campaign_id") and active.get("world_id"):
        return ensure_session_record(db, str(active["campaign_id"]), str(active["world_id"]))
    rec = ensure_session_record(db, default_campaign, default_world)
    _raw_set(db, _ACTIVE_KEY, {"campaign_id": rec.campaign_id, "world_id": rec.world_id})
    return rec


def set_active_session(
    db,
    campaign_id: str,
    world_id: str,
    *,
    label: str = "",
    retire_previous_world: bool = False,
    prev_session: SessionRecord | None = None,
) -> SessionRecord:
    cid = slug_id(campaign_id)
    wid = slug_id(world_id)
    rec = ensure_session_record(db, cid, wid, label=label)
    if retire_previous_world and prev_session and prev_session.world_id != wid:
        if prev_session.world_id not in rec.retired_world_ids:
            rec.retired_world_ids.append(prev_session.world_id)
    rec.updated_at = int(time.time())
    reg = load_registry(db)
    reg[session_key(cid, wid)] = rec.model_dump()
    save_registry(db, reg)
    _raw_set(db, _ACTIVE_KEY, {"campaign_id": cid, "world_id": wid})
    return rec


def bump_revision(db, campaign_id: str, world_id: str, *, commit: bool = False) -> int:
    rec = ensure_session_record(db, campaign_id, world_id)
    rec.revision += 1
    rec.updated_at = int(time.time())
    reg = load_registry(db)
    reg[session_key(rec.campaign_id, rec.world_id)] = rec.model_dump()
    _raw_set_no_commit(db, _REGISTRY_KEY, reg)
    if commit:
        db.commit()
    return rec.revision


def bump_branch_generation(db, campaign_id: str, world_id: str, *, commit: bool = False) -> int:
    """Increment the session's branch generation boundary on undo/restore/reset."""
    rec = ensure_session_record(db, campaign_id, world_id)
    rec.branch_generation += 1
    rec.updated_at = int(time.time())
    reg = load_registry(db)
    reg[session_key(rec.campaign_id, rec.world_id)] = rec.model_dump()
    _raw_set_no_commit(db, _REGISTRY_KEY, reg)
    if commit:
        db.commit()
    return rec.branch_generation


def list_sessions(db) -> list[SessionRecord]:
    reg = load_registry(db)
    out = [SessionRecord.model_validate(v) for v in reg.values() if isinstance(v, dict)]
    out.sort(key=lambda r: r.updated_at, reverse=True)
    return out


# ── Turn Log (DND-003, DND-006) ──────────────────────────────────────────────

def load_turn_log(db, campaign_id: str, world_id: str) -> list[TurnRecord]:
    raw = scoped_get(db, campaign_id, world_id, "turn_log", []) or []
    out: list[TurnRecord] = []
    for item in raw:
        try:
            out.append(TurnRecord.model_validate(item))
        except Exception:
            continue
    return out


def save_turn_log(db, campaign_id: str, world_id: str, turns: list[TurnRecord], *, commit: bool = True) -> None:
    # Bound history to last 250 turn records in active state
    trimmed = turns[-250:]
    scoped_set(db, campaign_id, world_id, "turn_log", [t.model_dump() for t in trimmed], commit=commit)


def find_turn(db, campaign_id: str, world_id: str, turn_id: str) -> TurnRecord | None:
    for t in reversed(load_turn_log(db, campaign_id, world_id)):
        if t.turn_id == turn_id:
            return t
    return None


def upsert_turn_record(db, record: TurnRecord, *, commit: bool = True) -> None:
    turns = load_turn_log(db, record.campaign_id, record.world_id)
    replaced = False
    for idx, existing in enumerate(turns):
        if existing.turn_id == record.turn_id:
            turns[idx] = record
            replaced = True
            break
    if not replaced:
        turns.append(record)
    save_turn_log(db, record.campaign_id, record.world_id, turns, commit=commit)


# ── Pending Checks (DND-004) ─────────────────────────────────────────────────

def load_pending_checks(db, campaign_id: str, world_id: str) -> dict[str, PendingCheck]:
    raw = scoped_get(db, campaign_id, world_id, "pending_checks", {}) or {}
    out: dict[str, PendingCheck] = {}
    if isinstance(raw, dict):
        for cid, payload in raw.items():
            try:
                out[cid] = PendingCheck.model_validate(payload)
            except Exception:
                continue
    return out


def save_pending_checks(db, campaign_id: str, world_id: str, checks: dict[str, PendingCheck], *, commit: bool = True) -> None:
    scoped_set(
        db,
        campaign_id,
        world_id,
        "pending_checks",
        {cid: c.model_dump() for cid, c in checks.items()},
        commit=commit,
    )


def create_pending_check(db, check: PendingCheck) -> PendingCheck:
    checks = load_pending_checks(db, check.campaign_id, check.world_id)
    checks[check.check_id] = check
    save_pending_checks(db, check.campaign_id, check.world_id, checks)
    return check


# ── Chat History scoped to active session ────────────────────────────────────

def load_session_messages(
    db,
    campaign_id: str,
    world_id: str,
    *,
    limit: int | None = None,
    legacy_fallback: bool = False,
) -> list[dict[str, Any]]:
    raw = scoped_get(db, campaign_id, world_id, "chat_messages", None)
    if raw is None and legacy_fallback:
        rows = db.query(ConversationLog).order_by(ConversationLog.id.asc()).all()
        msgs = [{"role": r.role, "content": r.content, "timestamp": r.timestamp or 0} for r in rows]
    else:
        msgs = list(raw or [])
    if limit is not None and limit > 0:
        return msgs[-limit:]
    return msgs


def append_session_message(
    db,
    campaign_id: str,
    world_id: str,
    role: str,
    content: str,
    *,
    commit: bool = True,
    legacy_fallback: bool = False,
) -> None:
    msgs = load_session_messages(db, campaign_id, world_id, legacy_fallback=legacy_fallback)
    msgs.append({"role": role, "content": content, "timestamp": int(time.time())})
    scoped_set(db, campaign_id, world_id, "chat_messages", msgs, commit=commit)
    if legacy_fallback:
        db.add(ConversationLog(role=role, content=content, timestamp=int(time.time())))
        if commit:
            db.commit()


def replace_session_messages(
    db,
    campaign_id: str,
    world_id: str,
    messages: list[dict[str, Any]],
    *,
    sync_legacy: bool = False,
    commit: bool = True,
) -> None:
    scoped_set(db, campaign_id, world_id, "chat_messages", copy.deepcopy(messages), commit=False)
    if sync_legacy:
        db.query(ConversationLog).delete()
        for m in messages:
            db.add(
                ConversationLog(
                    role=m.get("role", "assistant"),
                    content=m.get("content", ""),
                    timestamp=m.get("timestamp") or int(time.time()),
                )
            )
    if commit:
        db.commit()


# ── Reset helper scoped strictly to one session (DND-005) ────────────────────

def reset_session_state(
    db,
    campaign_id: str,
    world_id: str,
    *,
    clear_lore: bool = True,
    clear_character: bool = False,
    sync_legacy: bool = False,
) -> None:
    """Clear only this campaign/world's runtime keys — never other campaigns or catalogs."""
    prefix = scope_prefix(campaign_id, world_id)
    for key in SESSION_STATE_KEYS:
        if key == "world_lorebook" and not clear_lore:
            continue
        if key == "active_character" and not clear_character:
            continue
        _raw_delete_no_commit(db, f"{prefix}{key}")
    if not clear_character:
        char = scoped_get(db, campaign_id, world_id, "active_character", None, legacy_fallback=sync_legacy)
        if isinstance(char, dict):
            char = copy.deepcopy(char)
            max_hp = int(char.get("max_hp") or 20)
            char["max_hp"] = max_hp
            char["hp"] = max_hp
            char["dead"] = False
            scoped_set(db, campaign_id, world_id, "active_character", char, commit=False)
            if sync_legacy:
                _raw_set_no_commit(db, "active_character", char)
    if sync_legacy:
        db.query(ConversationLog).delete()
        for key in ("dm_director_notes", "dynamic_clocks", "mechanic_events", "turn_undo_log", "player_location"):
            _raw_set_no_commit(db, key, [] if key in ("dynamic_clocks", "mechanic_events", "turn_undo_log") else None)
        if clear_lore:
            _raw_set_no_commit(db, "world_lorebook", [])
        if clear_character:
            _raw_set_no_commit(db, "active_character", None)
    # Reset revision and advance branch generation on explicit reset
    rec = ensure_session_record(db, campaign_id, world_id)
    rec.revision = 0
    rec.world_time = 0
    rec.branch_generation += 1
    rec.updated_at = int(time.time())
    reg = load_registry(db)
    reg[session_key(rec.campaign_id, rec.world_id)] = rec.model_dump()
    _raw_set_no_commit(db, _REGISTRY_KEY, reg)
    db.commit()


# ── Projection Queue for retryable KG/Vector work (DND-003, DND-006) ─────────

def load_projection_queue(db, campaign_id: str, world_id: str) -> list[dict[str, Any]]:
    raw = scoped_get(db, campaign_id, world_id, "projection_queue", []) or []
    return list(raw) if isinstance(raw, list) else []


def save_projection_queue(db, campaign_id: str, world_id: str, items: list[dict[str, Any]]) -> None:
    scoped_set(db, campaign_id, world_id, "projection_queue", items[-100:])


def enqueue_projection(db, campaign_id: str, world_id: str, item: dict[str, Any]) -> None:
    q = load_projection_queue(db, campaign_id, world_id)
    q.append(item)
    save_projection_queue(db, campaign_id, world_id, q)
