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

from ..session_store import scoped_get, scoped_set

JurisdictionTier = Literal["undefined", "partially_established", "established", "historical"]

_JURISDICTION_KEY = "governance_jurisdiction"


class JurisdictionRecord(BaseModel):
    entity_id: str
    tier: JurisdictionTier = "undefined"
    facts: dict[str, Any] = Field(default_factory=dict)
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
    ) -> tuple[bool, str, JurisdictionRecord]:
        records = load_jurisdiction(db, campaign_id, world_id)
        existing = records.get(entity_id)

        if existing is None or existing.tier == "undefined":
            rec = JurisdictionRecord(entity_id=entity_id, tier=target_tier, facts=dict(new_facts))
            records[entity_id] = rec
            save_jurisdiction(db, campaign_id, world_id, records, commit=True)
            return True, "materialized_new", rec

        if existing.tier == "historical":
            return False, f"historical_immutable:{entity_id}", existing

        if existing.tier == "established":
            # Revisiting established entity never regenerates or overwrites existing facts
            conflicts = {k: (existing.facts[k], v) for k, v in new_facts.items() if k in existing.facts and existing.facts[k] != v}
            if conflicts and not source_event_id:
                return False, f"established_conflict_requires_event:{sorted(conflicts.keys())}", existing
            existing.facts.update(new_facts)
            existing.updated_at = int(time.time())
            records[entity_id] = existing
            save_jurisdiction(db, campaign_id, world_id, records, commit=True)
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
        save_jurisdiction(db, campaign_id, world_id, records, commit=True)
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
        if not provenance_event_id:
            return False, "provenance_event_required", rec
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
        rec.facts[field_name] = new_value
        rec.updated_at = int(time.time())
        records[entity_id] = rec
        save_jurisdiction(db, campaign_id, world_id, records, commit=True)
        return True, "historical_superseded_with_provenance", rec
