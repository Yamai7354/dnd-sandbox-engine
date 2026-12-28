"""Revision-aware world transaction gateway and durable receipts (DND-042).

Single local SQLite transaction persists:
1. Canonical world/session state mutation
2. Monotonic ``revision`` increment on ``SessionRecord``
3. Committed ``WorldEvent`` in deterministic order
4. ``ProposalReceipt`` (idempotent on same ID + payload hash; rejects conflicting reuse)
5. ``ProjectionOutboxEntry`` for asynchronous, recoverable KGK projection

Uses the SAME SQLite session and ``CampaignLockRegistry`` as ``session_store.py`` —
never an independent canonical world store.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..living_world import WorldEvent, WorldSimulationState, load_living_world, save_living_world
from ..session_store import (
    CampaignLockRegistry,
    bump_revision,
    ensure_session_record,
    scoped_get,
    scoped_set,
)
from .contracts import AgentContract, AgentRole, HostContext, Proposal, build_default_contracts, validate_proposal_authority

_RECEIPTS_KEY = "governance_receipts"
_OUTBOX_KEY = "governance_outbox"
MAX_RECEIPTS = 1000
MAX_OUTBOX = 500


class ProposalReceipt(BaseModel):
    """Durable receipt binding a proposal to scope, branch generation, and outcome."""

    proposal_id: str
    payload_hash: str
    campaign_id: str
    world_id: str
    branch_generation: int
    agent_id: str
    role: str
    command: str
    target_id: str
    expected_revision: int
    committed_revision: int | None = None
    status: Literal["committed", "rejected", "stale", "conflict", "failed"]
    reason: str = ""
    event_ids: list[str] = Field(default_factory=list)
    outbox_ids: list[str] = Field(default_factory=list)
    ts: int = Field(default_factory=lambda: int(time.time()))


class ProjectionOutboxEntry(BaseModel):
    """Durable cross-DB outbox item for idempotent KGK projection."""

    outbox_id: str = Field(default_factory=lambda: f"OBX-{uuid.uuid4().hex[:10].upper()}")
    campaign_id: str
    world_id: str
    branch_generation: int
    revision: int
    event_id: str
    event_kind: str
    target_namespace: str
    subject_key: str
    predicate: str
    object_key: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: Literal["pending", "projected", "failed", "superseded"] = "pending"
    attempts: int = 0
    last_error: str | None = None
    ts: int = Field(default_factory=lambda: int(time.time()))


def load_receipts(db, campaign_id: str, world_id: str) -> dict[str, ProposalReceipt]:
    raw = scoped_get(db, campaign_id, world_id, _RECEIPTS_KEY, {}) or {}
    out: dict[str, ProposalReceipt] = {}
    if isinstance(raw, dict):
        for pid, item in raw.items():
            try:
                out[pid] = ProposalReceipt.model_validate(item)
            except Exception:
                continue
    return out


def save_receipts(db, campaign_id: str, world_id: str, receipts: dict[str, ProposalReceipt], *, commit: bool = False) -> None:
    if len(receipts) > MAX_RECEIPTS:
        # Retain newest MAX_RECEIPTS deterministically (tie-break by proposal_id)
        keep_keys = [
            k
            for k, _ in sorted(
                receipts.items(),
                key=lambda kv: (kv[1].ts, kv[0]),
            )[-MAX_RECEIPTS:]
        ]
        receipts = {k: receipts[k] for k in keep_keys}
    scoped_set(db, campaign_id, world_id, _RECEIPTS_KEY, {k: v.model_dump() for k, v in receipts.items()}, commit=commit)


def load_outbox(db, campaign_id: str, world_id: str) -> list[ProjectionOutboxEntry]:
    raw = scoped_get(db, campaign_id, world_id, _OUTBOX_KEY, []) or []
    out: list[ProjectionOutboxEntry] = []
    if isinstance(raw, list):
        for item in raw:
            try:
                out.append(ProjectionOutboxEntry.model_validate(item))
            except Exception:
                continue
    return out


def save_outbox(db, campaign_id: str, world_id: str, entries: list[ProjectionOutboxEntry], *, commit: bool = False) -> None:
    scoped_set(db, campaign_id, world_id, _OUTBOX_KEY, [e.model_dump() for e in entries[-MAX_OUTBOX:]], commit=commit)


def invalidate_branch_outbox(db, campaign_id: str, world_id: str, new_branch_generation: int, *, commit: bool = True) -> int:
    """Mark pending outbox entries from older branch generations as superseded."""
    entries = load_outbox(db, campaign_id, world_id)
    count = 0
    for entry in entries:
        if entry.status == "pending" and entry.branch_generation < new_branch_generation:
            entry.status = "superseded"
            count += 1
    save_outbox(db, campaign_id, world_id, entries, commit=commit)
    return count


CommandHandler = Callable[
    [Any, HostContext, Proposal, WorldSimulationState],
    tuple[bool, str, list[WorldEvent], list[dict[str, Any]]],
]
"""Handler signature: ``(db, host_ctx, proposal, sim) -> (ok, reason, events, outbox_specs)``.

Handlers mutate ``sim`` (and any scoped KV via ``commit=False``) without committing;
the gateway commits or rolls back the entire transaction atomically.
"""


class WorldTransactionGateway:
    """Authoritative revision-aware gateway serializing agent & player mutations."""

    def __init__(
        self,
        *,
        contracts: dict[AgentRole, AgentContract] | None = None,
        locks: CampaignLockRegistry | None = None,
        handlers: dict[str, CommandHandler] | None = None,
    ) -> None:
        self.contracts = contracts or build_default_contracts()
        self.locks = locks or CampaignLockRegistry()
        self.handlers: dict[str, CommandHandler] = dict(handlers or {})

    def register_handler(self, command: str, handler: CommandHandler) -> None:
        self.handlers[command] = handler

    def get_receipt(self, db, campaign_id: str, world_id: str, proposal_id: str) -> ProposalReceipt | None:
        return load_receipts(db, campaign_id, world_id).get(proposal_id)

    def submit(
        self,
        db,
        host_ctx: HostContext,
        proposal: Proposal,
        *,
        inject_failure_before_commit: bool = False,
    ) -> dict[str, Any]:
        """Validate and atomically commit a typed ``Proposal`` inside one local SQLite tx."""
        cid, wid = host_ctx.campaign_id, host_ctx.world_id
        session = ensure_session_record(db, cid, wid)
        receipts = load_receipts(db, cid, wid)
        phash = proposal.payload_hash()

        # 1. Idempotency & conflicting reuse check
        existing = receipts.get(proposal.proposal_id)
        if existing is not None:
            if existing.payload_hash == phash and existing.branch_generation == session.branch_generation:
                return {
                    "accepted": existing.status == "committed",
                    "duplicate": True,
                    "receipt": existing.model_dump(),
                    "revision": session.revision,
                    "reason": "idempotent_replay",
                }
            reason = (
                "branch_mismatch"
                if existing.branch_generation != session.branch_generation
                else "conflicting_proposal_id_reuse"
            )
            return {
                "accepted": False,
                "duplicate": False,
                "status": "conflict",
                "reason": reason,
                "receipt": existing.model_dump(),
                "revision": session.revision,
            }

        # 2. Branch generation guard
        if host_ctx.branch_generation != session.branch_generation:
            rec = ProposalReceipt(
                proposal_id=proposal.proposal_id,
                payload_hash=phash,
                campaign_id=cid,
                world_id=wid,
                branch_generation=session.branch_generation,
                agent_id=host_ctx.agent_id,
                role=host_ctx.role.value,
                command=proposal.command.value,
                target_id=proposal.target_id,
                expected_revision=proposal.expected_revision,
                status="stale",
                reason=f"branch_generation_mismatch:{host_ctx.branch_generation}!={session.branch_generation}",
            )
            receipts[proposal.proposal_id] = rec
            save_receipts(db, cid, wid, receipts, commit=True)
            return {"accepted": False, "status": "stale", "reason": rec.reason, "receipt": rec.model_dump(), "revision": session.revision}

        # 3. Host-owned contract authority check
        allowed, auth_reason = validate_proposal_authority(host_ctx, proposal, self.contracts)
        if not allowed:
            rec = ProposalReceipt(
                proposal_id=proposal.proposal_id,
                payload_hash=phash,
                campaign_id=cid,
                world_id=wid,
                branch_generation=session.branch_generation,
                agent_id=host_ctx.agent_id,
                role=host_ctx.role.value,
                command=proposal.command.value,
                target_id=proposal.target_id,
                expected_revision=proposal.expected_revision,
                status="rejected",
                reason=auth_reason,
            )
            receipts[proposal.proposal_id] = rec
            save_receipts(db, cid, wid, receipts, commit=True)
            return {"accepted": False, "status": "rejected", "reason": auth_reason, "receipt": rec.model_dump(), "revision": session.revision}

        # 4. Expected revision check (stale writes rejected with replan context)
        if proposal.expected_revision != session.revision:
            reason = f"stale_revision:expected={proposal.expected_revision},current={session.revision}"
            rec = ProposalReceipt(
                proposal_id=proposal.proposal_id,
                payload_hash=phash,
                campaign_id=cid,
                world_id=wid,
                branch_generation=session.branch_generation,
                agent_id=host_ctx.agent_id,
                role=host_ctx.role.value,
                command=proposal.command.value,
                target_id=proposal.target_id,
                expected_revision=proposal.expected_revision,
                status="stale",
                reason=reason,
            )
            receipts[proposal.proposal_id] = rec
            save_receipts(db, cid, wid, receipts, commit=True)
            return {
                "accepted": False,
                "status": "stale",
                "reason": reason,
                "replan_context": {"current_revision": session.revision, "branch_generation": session.branch_generation},
                "receipt": rec.model_dump(),
                "revision": session.revision,
            }

        handler = self.handlers.get(proposal.command.value)
        if handler is None:
            reason = f"no_handler_registered:{proposal.command.value}"
            return {"accepted": False, "status": "rejected", "reason": reason, "revision": session.revision}

        # 5. Stage + validate + atomic local commit
        sim = load_living_world(db, cid, wid)
        before_event_ids = {e.event_id for e in sim.resolved_events}
        try:
            ok, reason, events, outbox_specs = handler(db, host_ctx, proposal, sim)
            if not ok:
                db.rollback()
                rec = ProposalReceipt(
                    proposal_id=proposal.proposal_id,
                    payload_hash=phash,
                    campaign_id=cid,
                    world_id=wid,
                    branch_generation=session.branch_generation,
                    agent_id=host_ctx.agent_id,
                    role=host_ctx.role.value,
                    command=proposal.command.value,
                    target_id=proposal.target_id,
                    expected_revision=proposal.expected_revision,
                    status="rejected",
                    reason=reason,
                )
                receipts = load_receipts(db, cid, wid)
                receipts[proposal.proposal_id] = rec
                save_receipts(db, cid, wid, receipts, commit=True)
                return {"accepted": False, "status": "rejected", "reason": reason, "receipt": rec.model_dump(), "revision": session.revision}

            if inject_failure_before_commit:
                raise RuntimeError("Injected pre-commit failure for fault-recovery test.")

            new_rev = bump_revision(db, cid, wid, commit=False)
            for ev in events:
                ev.status = "resolved"
                ev.resolved_at = sim.world_time
                if not any(existing.event_id==ev.event_id for existing in sim.resolved_events):
                    sim.resolved_events.append(ev)
            # Persist emitted consequences alongside the authoritative receipt.
            from ..causal_events import stage_events
            stage_events(db,cid,wid,branch=session.branch_generation,revision=new_rev,
                         events=[e for e in sim.resolved_events if e.event_id not in before_event_ids],
                         parents=[r.ref_id for r in proposal.causal_refs if r.ref_kind=="event"])
            save_living_world(db, cid, wid, sim, commit=False)

            outbox = load_outbox(db, cid, wid)
            new_outbox_ids: list[str] = []
            for spec in outbox_specs:
                entry = ProjectionOutboxEntry(
                    campaign_id=cid,
                    world_id=wid,
                    branch_generation=session.branch_generation,
                    revision=new_rev,
                    event_id=str(spec.get("event_id") or (events[0].event_id if events else proposal.proposal_id)),
                    event_kind=str(spec.get("event_kind") or proposal.command.value),
                    target_namespace=str(spec.get("target_namespace") or f"dnd:campaign:{cid}"),
                    subject_key=str(spec.get("subject_key") or proposal.target_id),
                    predicate=str(spec.get("predicate") or proposal.command.value),
                    object_key=str(spec.get("object_key") or proposal.proposal_id),
                    payload=dict(spec.get("payload") or {}),
                )
                outbox.append(entry)
                new_outbox_ids.append(entry.outbox_id)
            save_outbox(db, cid, wid, outbox, commit=False)

            rec = ProposalReceipt(
                proposal_id=proposal.proposal_id,
                payload_hash=phash,
                campaign_id=cid,
                world_id=wid,
                branch_generation=session.branch_generation,
                agent_id=host_ctx.agent_id,
                role=host_ctx.role.value,
                command=proposal.command.value,
                target_id=proposal.target_id,
                expected_revision=proposal.expected_revision,
                committed_revision=new_rev,
                status="committed",
                reason=reason or "committed",
                event_ids=[e.event_id for e in events],
                outbox_ids=new_outbox_ids,
            )
            receipts[proposal.proposal_id] = rec
            save_receipts(db, cid, wid, receipts, commit=False)
            db.commit()
            return {
                "accepted": True,
                "duplicate": False,
                "status": "committed",
                "revision": new_rev,
                "branch_generation": session.branch_generation,
                "event_ids": rec.event_ids,
                "outbox_ids": new_outbox_ids,
                "receipt": rec.model_dump(),
            }
        except Exception as exc:
            db.rollback()
            return {
                "accepted": False,
                "status": "failed",
                "reason": str(exc),
                "revision": ensure_session_record(db, cid, wid).revision,
            }
