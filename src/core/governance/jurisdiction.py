"""Creative jurisdiction and expandable world materialization (P9: DND-057).

Enforces the four lifecycle tiers for locations and entities:
- ``undefined``: may create freely within world laws, capacity, and stable IDs.
- ``partially_established``: may fill genuine gaps without contradicting canon.
- ``established``: may change only through validated, committed events.
- ``historical``: preserved immutable; corrections require explicit supersession + provenance.
"""

from __future__ import annotations

import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..session_store import scoped_get, scoped_set, ensure_session_record
from ..living_world import load_living_world

JurisdictionTier = Literal["undefined", "partially_established", "established", "historical"]

_JURISDICTION_KEY = "governance_jurisdiction"


class JurisdictionRecord(BaseModel):
    entity_id: str
    tier: JurisdictionTier = "undefined"
    facts: dict[str, Any] = Field(default_factory=dict)
    applied_event_ids: list[str] = Field(default_factory=list)
    supersessions: list[dict[str, Any]] = Field(default_factory=list)
    updated_at: int = Field(default_factory=lambda: int(time.time()))


def load_jurisdiction(db, campaign_id: str, world_id: str) -> dict[str, JurisdictionRecord]:
    raw = scoped_get(db, campaign_id, world_id, _JURISDICTION_KEY, {}) or {}
    out: dict[str, JurisdictionRecord] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                out[k] = JurisdictionRecord.model_validate(v)
            except Exception:
                continue
    return out


def save_jurisdiction(db, campaign_id: str, world_id: str, records: dict[str, JurisdictionRecord], *, commit: bool = True) -> None:
    scoped_set(db, campaign_id, world_id, _JURISDICTION_KEY, {k: v.model_dump() for k, v in records.items()}, commit=commit)


def _event_authorizes(db, campaign_id, world_id, event_id, entity_id, facts, action):
    if not event_id:
        return False
    branch = ensure_session_record(db, campaign_id, world_id).branch_generation
    expected = {"action": action, "entity_id": entity_id, "facts": facts}
    return any(e.event_id == event_id and e.status == "resolved"
               and e.branch_generation == branch and e.canon_effect == expected
               for e in load_living_world(db, campaign_id, world_id).resolved_events)


class CreativeJurisdictionGuard:
    """Validates gap-filling materialization and explicit historical supersessions."""

    def materialize(
        self,
        db,
        campaign_id: str,
        world_id: str,
        *,
        entity_id: str,
        new_facts: dict[str, Any],
        target_tier: JurisdictionTier = "established",
        source_event_id: str = "",
        commit: bool = True,
    ) -> tuple[bool, str, JurisdictionRecord]:
        records = load_jurisdiction(db, campaign_id, world_id)
        existing = records.get(entity_id)

        if existing is None or existing.tier == "undefined":
            rec = JurisdictionRecord(entity_id=entity_id, tier=target_tier, facts=dict(new_facts))
            records[entity_id] = rec
            save_jurisdiction(db, campaign_id, world_id, records, commit=commit)
            return True, "materialized_new", rec

        if existing.tier == "historical":
            return False, f"historical_immutable:{entity_id}", existing

        if existing.tier == "established":
            # Revisiting established entity never regenerates or overwrites existing facts
            conflicts = {k: (existing.facts[k], v) for k, v in new_facts.items() if k in existing.facts and existing.facts[k] != v}
            changes = {k: v for k, v in new_facts.items() if k not in existing.facts or existing.facts[k] != v}
            if changes and (source_event_id in existing.applied_event_ids or not _event_authorizes(db, campaign_id, world_id, source_event_id, entity_id, changes, "materialize")):
                return False, "established_change_requires_authorizing_event", existing
            if not changes:
                return True, "idempotent_revisit", existing
            existing.applied_event_ids.append(source_event_id)
            existing.facts.update(new_facts)
            existing.updated_at = int(time.time())
            records[entity_id] = existing
            save_jurisdiction(db, campaign_id, world_id, records, commit=commit)
            return True, "updated_via_event" if source_event_id else "idempotent_revisit", existing

        # partially_established: fill only genuine gaps
        contradictions = [k for k, v in new_facts.items() if k in existing.facts and existing.facts[k] != v]
        if contradictions:
            return False, f"contradicts_established_gaps:{sorted(contradictions)}", existing
        for k, v in new_facts.items():
            if k not in existing.facts:
                existing.facts[k] = v
        existing.tier = target_tier
        existing.updated_at = int(time.time())
        records[entity_id] = existing
        save_jurisdiction(db, campaign_id, world_id, records, commit=commit)
        return True, "gaps_filled", existing

    def supersede_historical(
        self,
        db,
        campaign_id: str,
        world_id: str,
        *,
        entity_id: str,
        field_name: str,
        new_value: Any,
        reason: str,
        provenance_event_id: str,
    ) -> tuple[bool, str, JurisdictionRecord | None]:
        records = load_jurisdiction(db, campaign_id, world_id)
        rec = records.get(entity_id)
        if rec is None:
            return False, f"entity_not_found:{entity_id}", None
        if provenance_event_id in rec.applied_event_ids or not _event_authorizes(db, campaign_id, world_id, provenance_event_id, entity_id, {field_name: new_value}, "supersede"):
            return False, "authorizing_provenance_event_required", rec
        old_val = rec.facts.get(field_name)
        rec.supersessions.append(
            {
                "field": field_name,
                "old_value": old_val,
                "new_value": new_value,
                "reason": reason,
                "provenance_event_id": provenance_event_id,
                "ts": int(time.time()),
            }
        )
        rec.applied_event_ids.append(provenance_event_id)
        rec.facts[field_name] = new_value
        rec.updated_at = int(time.time())
        records[entity_id] = rec
        save_jurisdiction(db, campaign_id, world_id, records, commit=True)
        return True, "historical_superseded_with_provenance", rec
