"""Individual intelligence, situated perception, and activity tracking (P8: DND-053–056).

Covers:
- DND-053: Shared ``ActorCognitionProfile`` for humans, nonverbal animals, and intelligent monsters.
  Keeps mechanical ability, actual skill, perceived capability, and willingness independent.
- DND-054: Situated perception and subjective evidence boundaries (direct vs hearsay vs inference).
- DND-055: Selective reasoning tiers (dormant / background / active / prominent) + MCR-compatible
  adapter protocol seam (no hard dependency on MCR).
- DND-056: Persistent intentions, pause/resume, intended vs attempted vs committed, bounded
  experiential adaptation.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from ..living_world import NPCActor, WorldEvent
from ..session_store import scoped_get, scoped_set
from ..world_emergence import BeliefStore, SubjectiveClaim

_COGNITION_KEY = "governance_cognition"
_ACTIVITIES_KEY = "governance_activities"

CognitionTier = Literal["dormant", "background", "active", "prominent"]


# ── DND-053: Shared Actor Cognition Profile ──────────────────────────────────

class ActorCognitionProfile(BaseModel):
    """Common schema for humans, nonverbal animals, and intelligent creatures."""

    actor_id: str
    kind: Literal["humanoid", "animal", "intelligent_creature"] = "humanoid"
    mechanical_ability: dict[str, int] = Field(default_factory=lambda: {"str": 10, "dex": 10, "int": 10})
    actual_skills: dict[str, float] = Field(default_factory=dict)
    perceived_capability: dict[str, float] = Field(default_factory=dict)
    willingness: dict[str, float] = Field(default_factory=lambda: {"cooperate": 0.5, "risk": 0.5})
    needs: dict[str, float] = Field(default_factory=lambda: {"safety": 0.5, "resources": 0.5})
    dispositions: dict[str, float] = Field(default_factory=dict)  # target_id -> -1.0..1.0
    learned_routines: list[str] = Field(default_factory=list)
    active_goals: list[str] = Field(default_factory=list)
    experience_refs: list[str] = Field(default_factory=list)
    tier: CognitionTier = "background"
    beliefs: BeliefStore = Field(default_factory=BeliefStore)
    migrated_from_npc: bool = False

    def is_willing(self, action_key: str, *, threshold: float = 0.4) -> bool:
        return self.willingness.get(action_key, 0.5) >= threshold


def migrate_npc_to_profile(actor: NPCActor, *, kind: Literal["humanoid", "animal", "intelligent_creature"] = "humanoid") -> ActorCognitionProfile:
    """Non-destructively wrap an existing ``NPCActor`` into an ``ActorCognitionProfile``."""
    beliefs = BeliefStore()
    for fact in actor.knowledge:
        beliefs.record_claim(
            SubjectiveClaim(
                owner_actor_id=actor.npc_id,
                subject_id=actor.npc_id,
                statement=fact,
                source_kind="legacy",
                confidence=0.8,
            )
        )
    disps = {k: max(-1.0, min(1.0, v / 10.0)) for k, v in actor.relationships.items()}
    return ActorCognitionProfile(
        actor_id=actor.npc_id,
        kind=kind,
        active_goals=list(actor.goals),
        dispositions=disps,
        beliefs=beliefs,
        migrated_from_npc=True,
    )


def load_cognition_profiles(db, campaign_id: str, world_id: str) -> dict[str, ActorCognitionProfile]:
    raw = scoped_get(db, campaign_id, world_id, _COGNITION_KEY, {}) or {}
    out: dict[str, ActorCognitionProfile] = {}
    if isinstance(raw, dict):
        for aid, payload in raw.items():
            try:
                out[aid] = ActorCognitionProfile.model_validate(payload)
            except Exception:
                continue
    return out


def save_cognition_profiles(db, campaign_id: str, world_id: str, profiles: dict[str, ActorCognitionProfile], *, commit: bool = True) -> None:
    scoped_set(db, campaign_id, world_id, _COGNITION_KEY, {k: v.model_dump() for k, v in profiles.items()}, commit=commit)


# ── DND-054: Situated Perception & Subjective Evidence Boundaries ────────────

def perceive_event(
    profile: ActorCognitionProfile,
    actor_location: str,
    event: WorldEvent,
    *,
    world_time: int,
    use_subjective_knowledge: bool = True,
) -> SubjectiveClaim | None:
    """Grant observation ONLY if event is co-located or explicitly targets the actor."""
    if not use_subjective_knowledge:
        return None
    can_observe = (
        event.discoverable
        and (
            (event.location and actor_location and event.location.lower() == actor_location.lower())
            or profile.actor_id in event.affected_entities
        )
    )
    if not can_observe:
        return None
    claim = SubjectiveClaim(
        owner_actor_id=profile.actor_id,
        subject_id=event.affected_entities[0] if event.affected_entities else event.event_id,
        statement=f"{event.title}: observed {event.interaction_kind} interaction" if event.interaction_kind else event.title,
        source_kind="direct",
        source_event_id=event.event_id,
        confidence=0.95,
        acquired_time=world_time,
    )
    if profile.beliefs.record_claim(claim):
        profile.experience_refs.append(event.event_id)
        return claim
    return None


def transfer_hearsay(
    speaker: ActorCognitionProfile,
    listener: ActorCognitionProfile,
    claim_id: str,
    *,
    world_time: int,
    confidence_decay: float = 0.7,
) -> SubjectiveClaim | None:
    """Attributable hearsay transfer — never mutates reality or erases prior claims."""
    src = next((c for c in speaker.beliefs.claims if c.claim_id == claim_id and c.is_current), None)
    if src is None:
        return None
    relayed = SubjectiveClaim(
        owner_actor_id=listener.actor_id,
        subject_id=src.subject_id,
        statement=src.statement,
        source_kind="hearsay",
        source_actor_id=speaker.actor_id,
        source_event_id=src.source_event_id,
        confidence=round(src.confidence * confidence_decay, 3),
        acquired_time=world_time,
    )
    return relayed if listener.beliefs.record_claim(relayed) else None


def invalidate_premise(profile: ActorCognitionProfile, event_id: str, *, reason: str = "premise_invalidated") -> int:
    """Mark current beliefs grounded in an invalidated event as non-current without erasing history."""
    count = 0
    for claim in profile.beliefs.claims:
        if claim.is_current and claim.source_event_id == event_id:
            claim.is_current = False
            count += 1
    return count


def build_actor_context(profile: ActorCognitionProfile, *, include_superseded: bool = False) -> dict[str, Any]:
    """Actor-local context strictly excluding world secrets, director notes, and other minds."""
    claims = [
        {
            "claim_id": c.claim_id,
            "statement": c.statement,
            "source_kind": c.source_kind,
            "source_actor_id": c.source_actor_id,
            "confidence": c.confidence,
            "is_current": c.is_current,
        }
        for c in profile.beliefs.claims
        if include_superseded or c.is_current
    ]
    return {
        "actor_id": profile.actor_id,
        "kind": profile.kind,
        "goals": list(profile.active_goals),
        "needs": dict(profile.needs),
        "dispositions": dict(profile.dispositions),
        "beliefs": claims,
    }


# ── DND-055: Selective Reasoning & Optional MCR-Compatible Adapter ───────────

class ActorReasonerProtocol(Protocol):
    """Protocol seam allowing deterministic baseline, optional LLM, or future MCR adapter."""

    def reason(self, actor_ctx: dict[str, Any], pressure: float) -> dict[str, Any]: ...


class DeterministicActorReasoner:
    """Zero-cost reproducible baseline reasoner driven purely by local beliefs/goals/needs."""

    def reason(self, actor_ctx: dict[str, Any], pressure: float) -> dict[str, Any]:
        needs = actor_ctx.get("needs") or {}
        beliefs = actor_ctx.get("beliefs") or []
        goals = actor_ctx.get("goals") or []
        if needs.get("safety", 0.5) > 0.75:
            return {"action": "seek_safety", "reason": "high_safety_need", "source": "deterministic"}
        if beliefs:
            latest = beliefs[-1]["statement"]
            if "shortage" in latest.lower() or "stolen" in latest.lower() or "attack" in latest.lower():
                return {"action": "investigate_claim", "reason": latest, "source": "deterministic"}
        if actor_ctx.get("ecology") and needs.get("resources",0) >= 0.5:
            from ..ecology import choose_creature_action
            return {"action":choose_creature_action(actor_ctx["ecology"]),"reason":"ecological_need","source":"deterministic"}
        if goals:
            from ..living_world import choose_goal_action
            return {"action": choose_goal_action(goals, int(actor_ctx.get("resources", 1))), "reason": goals[0], "source": "deterministic"}
        return {"action": "hold", "reason": "low_pressure", "source": "deterministic"}


class ModelRouterActorReasoner:
    """Optional LLM actor reasoner bound to the existing ``ModelRouter`` (disabled by default).

    Refuses to invoke the router unless ``enabled=True`` is explicitly passed after approval.
    """

    def __init__(self, router: Any, *, enabled: bool = False, task_type: str = "logic") -> None:
        self._router = router
        self._enabled = enabled
        self._task_type = task_type

    async def reason_async(self, actor_ctx: dict[str, Any], pressure: float, *, usage_ledger: Any | None = None) -> dict[str, Any]:
        if not self._enabled:
            raise PermissionError("LLM actor reasoning is disabled pending explicit cost approval.")
        import json

        prompt = (
            "Choose one action from hold, gather_resources, scheme, investigate, patrol, pursue_goal, seek_safety, investigate_claim, forage, defend, flee, attack. Return concise JSON action object {\"action\": str, \"reason\": str} "
            f"for actor context (pressure={pressure}):\n{json.dumps(actor_ctx)}"
        )
        raw = await self._router.generate_text(
            messages=[{"role": "user", "content": prompt}],
            task_type=self._task_type,
        )
        if usage_ledger is not None:
            usage_ledger.record_model_call(
                provider="model_router",
                model=str(getattr(self._router, "logic_model", "unknown")),
                input_tokens=None,
                output_tokens=None,
                estimated_cost_usd=None,
                is_substitute=False,
            )
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("action"):
                return {"action": str(parsed["action"]), "reason": str(parsed.get("reason") or ""), "source": "model_router"}
        except Exception:
            pass
        return {"action": "hold", "reason": "unparseable_model_output", "source": "model_router"}


def compute_actor_pressure(profile: ActorCognitionProfile, *, has_new_evidence: bool = False, has_conflict: bool = False) -> float:
    """Compute domain/actor urgency pressure (distinct from compute governor availability)."""
    need_pressure = max(profile.needs.values()) if profile.needs else 0.0
    score = 0.2 + 0.35 * need_pressure
    if has_new_evidence:
        score += 0.25
    if has_conflict:
        score += 0.25
    return round(min(1.0, score), 3)


def assign_tier(pressure: float, *, active_threshold: float = 0.5, prominent_threshold: float = 0.8, adaptive: bool = True) -> CognitionTier:
    if not adaptive:
        return "background"
    if pressure >= prominent_threshold:
        return "prominent"
    if pressure >= active_threshold:
        return "active"
    if pressure >= 0.25:
        return "background"
    return "dormant"


# ── DND-056: Persistent Intentions, Activity Tracking & Adaptation ───────────

class ActorActivity(BaseModel):
    activity_id: str = Field(default_factory=lambda: f"ACT-{uuid.uuid4().hex[:8].upper()}")
    actor_id: str
    goal: str
    intended_action: str
    attempted_action: str = ""
    committed_event_id: str = ""
    progress: int = 0
    required_progress: int = 2
    status: Literal["intended", "in_progress", "paused", "completed", "interrupted", "refused"] = "intended"
    interruption_reason: str = ""
    updated_at_time: int = 0


def load_activities(db, campaign_id: str, world_id: str) -> list[ActorActivity]:
    raw = scoped_get(db, campaign_id, world_id, _ACTIVITIES_KEY, []) or []
    out: list[ActorActivity] = []
    if isinstance(raw, list):
        for item in raw:
            try:
                out.append(ActorActivity.model_validate(item))
            except Exception:
                continue
    return out


def save_activities(db, campaign_id: str, world_id: str, activities: list[ActorActivity], *, commit: bool = True) -> None:
    scoped_set(db, campaign_id, world_id, _ACTIVITIES_KEY, [a.model_dump() for a in activities[-300:]], commit=commit)


def adapt_from_experience(
    profile: ActorCognitionProfile,
    *,
    target_id: str,
    disposition_delta: float,
    routine: str | None = None,
    max_step: float = 0.25,
) -> None:
    """Bounded experiential adaptation — never overwrites seed identity or history."""
    clamped = max(-max_step, min(max_step, disposition_delta))
    cur = profile.dispositions.get(target_id, 0.0)
    profile.dispositions[target_id] = round(max(-1.0, min(1.0, cur + clamped)), 3)
    if routine and routine not in profile.learned_routines:
        profile.learned_routines.append(routine)
