"""Explicit player vs world-author modes and hardened canon materialization (DND-078 & DND-079).

Guarantees:
- Host-owned scoped grants distinguish ordinary ``player`` intent from ``author`` editing.
- Players cannot impersonate authors to conjure entities or rewrite world rules.
- Canon materialization verifies the authorizing ``source_event_id`` actually exists
  in the exact ``(campaign_id, world_id, branch_generation)`` scope — never accepting
  an arbitrary nonempty string as proof.
- Historical amendments record explicit provenance forward without silent rewrites.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from .living_world import load_living_world
from .session_store import ensure_session_record, scoped_get, scoped_set

_AMENDMENTS_KEY = "canon_amendments"


class ScopedGrant(BaseModel):
    mode: Literal["player", "author"]
    campaign_id: str
    world_id: str
    branch_generation: int
    granted_by: str = "host"
    allow_content_creation: bool = False
    allow_rule_amendment: bool = False


def make_player_grant(campaign_id: str, world_id: str, branch_generation: int = 0) -> ScopedGrant:
    return ScopedGrant(
        mode="player",
        campaign_id=campaign_id,
        world_id=world_id,
        branch_generation=branch_generation,
        allow_content_creation=False,
        allow_rule_amendment=False,
    )


def make_author_grant(campaign_id: str, world_id: str, branch_generation: int = 0) -> ScopedGrant:
    return ScopedGrant(
        mode="author",
        campaign_id=campaign_id,
        world_id=world_id,
        branch_generation=branch_generation,
        allow_content_creation=True,
        allow_rule_amendment=True,
    )


def authorize_content_proposal(grant: ScopedGrant, *, action: Literal["create_content", "amend_rule"]) -> tuple[bool, str]:
    """Enforce explicit separation between ordinary player mode and world-author mode."""
    if action == "create_content":
        if grant.mode != "author" or not grant.allow_content_creation:
            return False, "player_cannot_impersonate_author"
        return True, "authorized_author_creation"
    if action == "amend_rule":
        if grant.mode != "author" or not grant.allow_rule_amendment:
            return False, "player_cannot_amend_world_rules"
        return True, "authorized_rule_amendment"
    return False, f"unknown_action:{action}"


def verify_source_event_exists(
    db,
    *,
    campaign_id: str,
    world_id: str,
    branch_generation: int,
    source_event_id: str,
) -> tuple[bool, str]:
    """DND-079: verify ``source_event_id`` actually exists in the correct scope and branch."""
    if not source_event_id or not source_event_id.strip():
        return False, "missing_source_event_id"
    session = ensure_session_record(db, campaign_id, world_id)
    if session.branch_generation != branch_generation:
        return False, "branch_generation_mismatch"
    sim = load_living_world(db, campaign_id, world_id)
    known_ids = {ev.event_id for ev in sim.resolved_events if ev.branch_generation in (None, branch_generation)}
    if source_event_id not in known_ids:
        return False, f"source_event_not_found:{source_event_id}"
    return True, "verified"


def deterministic_materialization_id(world_id: str, source_event_id: str, entity_kind: str, label: str) -> str:
    raw = "|".join(["MAT", world_id, source_event_id, entity_kind, label.strip().lower()])
    return f"MAT-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:10].upper()}"


def record_canon_amendment(
    db,
    grant: ScopedGrant,
    *,
    target_id: str,
    summary: str,
    reason: str,
    supersedes_id: str | None = None,
) -> dict[str, Any]:
    """Append an explicit historical amendment with provenance (never silent overwrite)."""
    ok, msg = authorize_content_proposal(grant, action="amend_rule")
    if not ok:
        raise PermissionError(msg)
    if ensure_session_record(db, grant.campaign_id, grant.world_id).branch_generation != grant.branch_generation:
        raise PermissionError("stale_author_grant")
    amendments = scoped_get(db, grant.campaign_id, grant.world_id, _AMENDMENTS_KEY, []) or []
    rec = {
        "amendment_id": f"AMD-{len(amendments) + 1:04d}",
        "campaign_id": grant.campaign_id,
        "world_id": grant.world_id,
        "branch_generation": grant.branch_generation,
        "target_id": target_id,
        "summary": summary,
        "reason": reason,
        "supersedes_id": supersedes_id,
        "recorded_by": grant.granted_by,
        "ts": time.time(),
    }
    amendments.append(rec)
    scoped_set(db, grant.campaign_id, grant.world_id, _AMENDMENTS_KEY, amendments, commit=True)
    return rec


def list_canon_amendments(db, campaign_id: str, world_id: str) -> list[dict[str, Any]]:
    raw = scoped_get(db, campaign_id, world_id, _AMENDMENTS_KEY, []) or []
    return list(raw) if isinstance(raw, list) else []
