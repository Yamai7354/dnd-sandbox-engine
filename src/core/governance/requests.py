"""Typed cross-agent requests and domain-local working records (DND-045).

Guarantees:
- Request creation NEVER confers authority; receiver revalidates permissions.
- Duplicate, circular, expired, and excessive-depth requests resolve explicitly.
- Plans and intentions stay separate from committed outcomes; no raw private reasoning.
- Save/resume preserves records with branch generation invalidation.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..session_store import scoped_get, scoped_set
from .contracts import AgentRole, CrossAgentRequest, ROLE_ALLOWED_COMMANDS

_REQUESTS_KEY = "governance_requests"
_WORKING_KEY = "governance_working_records"


class StoredRequestRecord(BaseModel):
    request: CrossAgentRequest
    branch_generation: int = 0
    status: Literal["pending", "accepted", "rejected", "expired", "duplicate", "cycle", "depth_exceeded", "superseded"] = "pending"
    reason: str = ""
    ts: int = Field(default_factory=lambda: int(time.time()))


class DomainWorkingRecord(BaseModel):
    """Domain-local plan/intention record strictly separate from committed outcomes."""

    record_id: str = Field(default_factory=lambda: f"WRK-{uuid.uuid4().hex[:8].upper()}")
    owner_agent_id: str
    role: AgentRole
    branch_generation: int = 0
    kind: Literal["plan", "intention", "pending_hypothesis", "deferred_note"] = "plan"
    summary: str
    target_id: str = ""
    causal_event_ids: list[str] = Field(default_factory=list)
    outcome_status: Literal["uncommitted", "committed", "abandoned", "superseded"] = "uncommitted"
    committed_event_id: str = ""
    ts: int = Field(default_factory=lambda: int(time.time()))


def load_requests(db, campaign_id: str, world_id: str) -> list[StoredRequestRecord]:
    raw = scoped_get(db, campaign_id, world_id, _REQUESTS_KEY, []) or []
    out: list[StoredRequestRecord] = []
    if isinstance(raw, list):
        for item in raw:
            try:
                out.append(StoredRequestRecord.model_validate(item))
            except Exception:
                continue
    return out


def save_requests(db, campaign_id: str, world_id: str, items: list[StoredRequestRecord], *, commit: bool = True) -> None:
    scoped_set(db, campaign_id, world_id, _REQUESTS_KEY, [i.model_dump() for i in items[-300:]], commit=commit)


def load_working_records(db, campaign_id: str, world_id: str) -> list[DomainWorkingRecord]:
    raw = scoped_get(db, campaign_id, world_id, _WORKING_KEY, []) or []
    out: list[DomainWorkingRecord] = []
    if isinstance(raw, list):
        for item in raw:
            try:
                out.append(DomainWorkingRecord.model_validate(item))
            except Exception:
                continue
    return out


def save_working_records(db, campaign_id: str, world_id: str, items: list[DomainWorkingRecord], *, commit: bool = True) -> None:
    scoped_set(db, campaign_id, world_id, _WORKING_KEY, [i.model_dump() for i in items[-300:]], commit=commit)


def invalidate_branch_requests(db, campaign_id: str, world_id: str, new_branch_generation: int, *, commit: bool = True) -> int:
    reqs = load_requests(db, campaign_id, world_id)
    count = 0
    for r in reqs:
        if r.status == "pending" and r.branch_generation < new_branch_generation:
            r.status = "superseded"
            r.reason = f"branch_generation_advanced_to_{new_branch_generation}"
            count += 1
    save_requests(db, campaign_id, world_id, reqs, commit=commit)
    return count


class CrossAgentRequestBus:
    """Validated asynchronous game-time handoff bus for typed cross-domain requests."""

    def __init__(self, *, max_depth: int = 4) -> None:
        self.max_depth = max_depth

    def submit(
        self,
        db,
        campaign_id: str,
        world_id: str,
        request: CrossAgentRequest,
        *,
        current_world_time: int,
        branch_generation: int = 0,
    ) -> StoredRequestRecord:
        records = load_requests(db, campaign_id, world_id)

        # Duplicate check
        for existing in records:
            if existing.request.request_id == request.request_id:
                return StoredRequestRecord(
                    request=request,
                    branch_generation=branch_generation,
                    status="duplicate",
                    reason="request_id_already_exists",
                )

        # Cycle check
        cycle_key = f"{request.target_role.value}:{request.target_entity_id}"
        if cycle_key in request.lineage or request.request_id in request.lineage:
            rec = StoredRequestRecord(
                request=request,
                branch_generation=branch_generation,
                status="cycle",
                reason=f"circular_request_detected:{cycle_key}",
            )
            records.append(rec)
            save_requests(db, campaign_id, world_id, records, commit=True)
            return rec

        # Depth check
        if request.depth > self.max_depth:
            rec = StoredRequestRecord(
                request=request,
                branch_generation=branch_generation,
                status="depth_exceeded",
                reason=f"max_depth_exceeded:{request.depth}>{self.max_depth}",
            )
            records.append(rec)
            save_requests(db, campaign_id, world_id, records, commit=True)
            return rec

        # Expiry check
        if request.expires_at_time < current_world_time:
            rec = StoredRequestRecord(
                request=request,
                branch_generation=branch_generation,
                status="expired",
                reason=f"expired:{request.expires_at_time}<{current_world_time}",
            )
            records.append(rec)
            save_requests(db, campaign_id, world_id, records, commit=True)
            return rec

        rec = StoredRequestRecord(
            request=request,
            branch_generation=branch_generation,
            status="pending",
            reason="queued",
        )
        records.append(rec)
        save_requests(db, campaign_id, world_id, records, commit=True)
        return rec

    def accept_as_receiver(
        self,
        db,
        campaign_id: str,
        world_id: str,
        request_id: str,
        *,
        receiver_role: AgentRole,
        current_revision: int,
        current_world_time: int,
    ) -> StoredRequestRecord | None:
        """Receiver revalidates authority, expiry, and revision independently."""
        records = load_requests(db, campaign_id, world_id)
        target = next((r for r in records if r.request.request_id == request_id), None)
        if target is None or target.status != "pending":
            return target
        req = target.request
        if req.target_role != receiver_role:
            target.status = "rejected"
            target.reason = f"wrong_receiver_role:{receiver_role.value}!={req.target_role.value}"
        elif req.expires_at_time < current_world_time:
            target.status = "expired"
            target.reason = f"expired_before_handling:{req.expires_at_time}<{current_world_time}"
        elif req.requested_command not in ROLE_ALLOWED_COMMANDS.get(receiver_role, frozenset()):
            target.status = "rejected"
            target.reason = f"command_not_allowed_for_receiver:{receiver_role.value}:{req.requested_command.value}"
        elif req.expected_revision != current_revision:
            target.status = "rejected"
            target.reason = f"stale_request_revision:{req.expected_revision}!={current_revision}"
        else:
            target.status = "accepted"
            target.reason = "revalidated_by_receiver"
        save_requests(db, campaign_id, world_id, records, commit=True)
        return target
