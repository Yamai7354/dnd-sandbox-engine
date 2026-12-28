"""Bounded event dispatcher and deterministic activation scheduler (DND-044).

Guarantees:
- Only committed events enqueue jobs.
- Deduplicates by ``event_id:agent_id``.
- Separates domain/actor urgency (``pressure``) from compute availability (budget).
- Enforces per-turn call/action/token caps and ``max_causal_depth``.
- Anti-starvation aging boosts deferred jobs across turns so backlog is visible and fair.
- Respects ``GovernanceSwitches`` (disabled / shadow / active / deterministic).
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..living_world import WorldEvent
from ..session_store import scoped_get, scoped_set
from .contracts import AgentRole
from .switches import GovernanceSwitches

_JOBS_KEY = "governance_jobs"


class ScheduledJob(BaseModel):
    job_id: str = Field(default_factory=lambda: f"JOB-{uuid.uuid4().hex[:8].upper()}")
    dedupe_key: str
    event_id: str
    agent_id: str
    role: AgentRole
    branch_generation: int = 0
    causal_depth: int = 0
    base_pressure: float = Field(default=0.5, ge=0.0, le=1.0)
    age_turns: int = 0
    estimated_calls: int = 1
    estimated_tokens: int = 200
    status: Literal["pending", "deferred", "running", "completed", "cancelled", "superseded", "shadow_logged"] = "pending"
    reason: str = ""
    enqueued_at_world_time: int = 0
    event_snapshot: dict[str, Any] | None = None
    ts: int = Field(default_factory=lambda: int(time.time()))

    def effective_priority(self, aging_per_turn: float) -> float:
        return min(2.0, self.base_pressure + self.age_turns * aging_per_turn)


def load_jobs(db, campaign_id: str, world_id: str) -> list[ScheduledJob]:
    raw = scoped_get(db, campaign_id, world_id, _JOBS_KEY, []) or []
    out: list[ScheduledJob] = []
    if isinstance(raw, list):
        for item in raw:
            try:
                out.append(ScheduledJob.model_validate(item))
            except Exception:
                continue
    return out


def save_jobs(db, campaign_id: str, world_id: str, jobs: list[ScheduledJob], *, commit: bool = True) -> None:
    # A bounded terminal history must not silently discard queued evidence.
    live={"pending","deferred","running"}
    keep={j.job_id for j in [j for j in jobs if j.status not in live][-400:]}
    scoped_set(db, campaign_id, world_id, _JOBS_KEY, [j.model_dump() for j in jobs if j.status in live or j.job_id in keep], commit=commit)


def invalidate_branch_jobs(db, campaign_id: str, world_id: str, new_branch_generation: int, *, commit: bool = True) -> int:
    jobs = load_jobs(db, campaign_id, world_id)
    count = 0
    for j in jobs:
        if j.status in ("pending", "deferred", "running") and j.branch_generation < new_branch_generation:
            j.status = "superseded"
            j.reason = f"branch_generation_advanced_to_{new_branch_generation}"
            count += 1
    save_jobs(db, campaign_id, world_id, jobs, commit=commit)
    return count


class BoundedEventDispatcher:
    """Routes committed world events to subscribed agents under strict budgets."""

    def __init__(self, *, switches: GovernanceSwitches | None = None) -> None:
        self.switches = switches or GovernanceSwitches()

    def enqueue_from_event(
        self,
        db,
        campaign_id: str,
        world_id: str,
        event: WorldEvent,
        *,
        subscribers: list[tuple[str, AgentRole, float]],
        branch_generation: int = 0,
        causal_depth: int = 0,
        world_time: int = 0,
        commit: bool = True,
    ) -> list[ScheduledJob]:
        """Enqueue jobs ONLY for committed (resolved) events; dedupe strictly."""
        if event.status != "resolved":
            return []

        jobs = load_jobs(db, campaign_id, world_id)
        existing_keys = {j.dedupe_key for j in jobs}
        created: list[ScheduledJob] = []

        for agent_id, role, pressure in subscribers:
            dkey = f"{event.event_id}:{agent_id}:{branch_generation}"
            if dkey in existing_keys:
                continue
            mode = self.switches.effective_mode(role.value)
            if mode == "disabled":
                continue
            if causal_depth > self.switches.max_causal_depth:
                job = ScheduledJob(
                    dedupe_key=dkey,
                    event_id=event.event_id,
                    agent_id=agent_id,
                    role=role,
                    branch_generation=branch_generation,
                    causal_depth=causal_depth,
                    base_pressure=pressure,
                    status="deferred",
                    reason=f"causal_depth_limit:{causal_depth}>{self.switches.max_causal_depth}",
                    enqueued_at_world_time=world_time,
                    event_snapshot=event.model_dump(),
                )
            else:
                job = ScheduledJob(
                    dedupe_key=dkey,
                    event_id=event.event_id,
                    agent_id=agent_id,
                    role=role,
                    branch_generation=branch_generation,
                    causal_depth=causal_depth,
                    base_pressure=pressure,
                    status="pending",
                    enqueued_at_world_time=world_time,
                    event_snapshot=event.model_dump(),
                )
            jobs.append(job)
            existing_keys.add(dkey)
            created.append(job)

        save_jobs(db, campaign_id, world_id, jobs, commit=commit)
        return created

    def select_batch(
        self,
        db,
        campaign_id: str,
        world_id: str,
        *,
        branch_generation: int = 0,
        excluded_roles: frozenset[AgentRole] = frozenset(),
        max_actor_jobs: int | None = None,
        unavailable_entities: frozenset[tuple[AgentRole, str]] = frozenset(),
        commit: bool = True,
        mark_running: bool = False,
    ) -> tuple[list[ScheduledJob], list[ScheduledJob]]:
        """Select the highest-priority fair batch within turn budgets; defer excess visibly."""
        jobs = load_jobs(db, campaign_id, world_id)
        candidates = [
            j
            for j in jobs
            if j.status in ("pending", "deferred")
            and j.branch_generation == branch_generation
            and j.causal_depth <= self.switches.max_causal_depth
        ]
        # Stable deterministic ordering: effective priority desc, then role/agent/event asc (never random UUID)
        candidates.sort(
            key=lambda j: (
                -j.effective_priority(self.switches.starvation_aging_per_turn),
                j.role.value,
                j.agent_id,
                j.event_id,
            )
        )

        selected: list[ScheduledJob] = []
        deferred: list[ScheduledJob] = []
        used_calls = 0
        used_tokens = 0
        used_actions = 0

        selected_entities: set[tuple[AgentRole, str]] = set()
        actor_jobs = 0
        for job in candidates:
            identity = (job.role, job.agent_id)
            autonomous = job.role in (AgentRole.ACTOR, AgentRole.FACTION)
            if job.role in excluded_roles:
                job.status = "cancelled"
                job.reason = "baseline_authority"
                continue
            if autonomous and (identity in unavailable_entities or identity in selected_entities
                               or (job.role == AgentRole.ACTOR and max_actor_jobs is not None and actor_jobs >= max_actor_jobs)):
                job.status = "deferred"
                job.age_turns += 1
                job.reason = "autonomous_slot_deferred"
                deferred.append(job)
                continue
            if (
                used_actions + 1 > self.switches.max_actions_per_turn
                or used_calls + job.estimated_calls > self.switches.max_calls_per_turn
                or used_tokens + job.estimated_tokens > self.switches.max_tokens_per_turn
            ):
                job.status = "deferred"
                job.age_turns += 1
                job.reason = "budget_deferred"
                deferred.append(job)
                continue
            mode = self.switches.effective_mode(job.role.value)
            if mode == "disabled":
                job.status = "cancelled"
                job.reason = "role_disabled"
                continue
            if mode == "shadow":
                job.status = "shadow_logged"
                job.reason = "shadow_mode_no_mutation"
                selected.append(job)
            else:
                job.status = "running" if mark_running else "completed"
                job.reason = "selected"
                selected.append(job)
            if autonomous:
                selected_entities.add(identity)
                if job.role == AgentRole.ACTOR:
                    actor_jobs += 1
            used_actions += 1
            used_calls += job.estimated_calls
            used_tokens += job.estimated_tokens

        save_jobs(db, campaign_id, world_id, jobs, commit=commit)
        return selected, deferred
