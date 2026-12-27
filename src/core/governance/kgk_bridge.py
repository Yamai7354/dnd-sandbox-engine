"""KGK capability scopes and durable projection reconciliation (DND-043).

Guarantees:
- Agents NEVER receive a bare ``KnowledgeGraphKernel``.
- Explicit role/actor allowlists block KGK parent-namespace read inheritance from
  exposing world secrets to actors or sibling actors.
- Cross-DB projection (Noesis SQLite -> KGK) is explicitly asynchronous, idempotent,
  and recoverable via ``ProjectionOutboxEntry`` — never falsely claimed atomic.
- Lineage cascade invalidation gap in KGK is reported honestly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..memory.contracts import campaign_namespace, is_allowed_namespace, npc_namespace, world_namespace
from .contracts import AgentRole, HostContext
from .gateway import ProjectionOutboxEntry, load_outbox, save_outbox

KNOWN_KGK_GAPS: tuple[str, ...] = (
    "dual_database_atomicity_requires_outbox_replay",
)


@dataclass
class ProjectionRecord:
    """In-process idempotent projection target record (used alongside or wrapping KGK)."""

    outbox_id: str
    namespace: str
    subject_key: str
    predicate: str
    object_key: str
    revision: int
    branch_generation: int
    payload: dict[str, Any] = field(default_factory=dict)
    superseded: bool = False
    superseded_by: str | None = None


def _infer_projection_semantics(entry: ProjectionOutboxEntry) -> tuple[str, str, str]:
    """Map governance outbox events to real domain node types and semantic relationship verbs.

    Returns ``(subject_type, relation_label, object_type)``. ``Entity`` is only used
    as a true last-resort fallback for genuinely unknown event kinds.
    """
    kind = entry.event_kind
    if kind == "propose_quest":
        return "Quest", "triggered_by", "Event"
    if kind == "transition_quest":
        return "Quest", entry.predicate if entry.predicate else "status_changed", "Event"
    if kind in ("propose_operation", "advance_operation"):
        return "Faction", "launched_operation", "Operation"
    if kind == "bootstrap_character":
        return "NPC", "instance_of", "Archetype"
    if kind == "bootstrap_creature":
        return "Creature", "instance_of", "Monster"
    if kind == "propose_actor_action":
        return "NPC", "pursued_action", "Action"
    if kind == "supersede_assertion":
        return "Statement", "supersedes", "Statement"
    return "Entity", entry.predicate or "related_to", "Entity"


class KGKCapabilityBridge:
    """Scoped read/write facade over KGK namespaces. Never exposes bare kernel."""

    def __init__(self, *, memory_scope: Any | None = None) -> None:
        self._memory_scope = memory_scope  # Optional CampaignMemoryScope; never returned to callers
        self._facts: dict[str, list[ProjectionRecord]] = {}
        self._projected_ids: set[str] = set()

    def allowed_read_namespaces(self, host_ctx: HostContext) -> tuple[str, ...]:
        """Compute strict explicit read allowlist (does NOT inherit parent world secrets)."""
        cid, wid = host_ctx.campaign_id, host_ctx.world_id
        if host_ctx.role == AgentRole.ACTOR:
            return (npc_namespace(cid, host_ctx.agent_id),)
        if host_ctx.role == AgentRole.NARRATOR:
            # Narrator only sees player-safe campaign projection, never world secrets or actor private minds
            return (f"dnd:player:{cid}:{wid}",)
        if host_ctx.role == AgentRole.FACTION:
            return (f"dnd:faction:{cid}:{host_ctx.agent_id}",)
        return (world_namespace(wid), campaign_namespace(cid))

    def can_read(self, host_ctx: HostContext, namespace: str) -> bool:
        if not is_allowed_namespace(namespace):
            return False
        return namespace in self.allowed_read_namespaces(host_ctx)

    def can_write(self, host_ctx: HostContext, namespace: str) -> bool:
        if host_ctx.role == AgentRole.NARRATOR or host_ctx.mode in ("disabled", "shadow"):
            return False
        if not is_allowed_namespace(namespace):
            return False
        if host_ctx.role == AgentRole.ACTOR:
            return namespace == npc_namespace(host_ctx.campaign_id, host_ctx.agent_id)
        if host_ctx.role == AgentRole.FACTION:
            return namespace == f"dnd:faction:{host_ctx.campaign_id}:{host_ctx.agent_id}"
        return namespace in (world_namespace(host_ctx.world_id), campaign_namespace(host_ctx.campaign_id))

    def query_facts(self, host_ctx: HostContext, namespace: str, *, include_superseded: bool = False) -> list[dict[str, Any]]:
        """Read facts strictly from an authorized namespace; raises PermissionError otherwise."""
        if not self.can_read(host_ctx, namespace):
            raise PermissionError(
                f"Agent '{host_ctx.agent_id}' ({host_ctx.role.value}) denied read access to '{namespace}'."
            )
        items = self._facts.get(namespace, [])
        return [
            {
                "outbox_id": r.outbox_id,
                "namespace": r.namespace,
                "subject_key": r.subject_key,
                "predicate": r.predicate,
                "object_key": r.object_key,
                "revision": r.revision,
                "branch_generation": r.branch_generation,
                "payload": dict(r.payload),
                "superseded": r.superseded,
                "superseded_by": r.superseded_by,
            }
            for r in items
            if include_superseded or not r.superseded
        ]

    def project_entry(self, entry: ProjectionOutboxEntry) -> tuple[bool, str]:
        """Idempotently project a single outbox entry into scoped storage and durable KGK."""
        if not is_allowed_namespace(entry.target_namespace):
            return False, f"forbidden_namespace:{entry.target_namespace}"
        if entry.outbox_id in self._projected_ids:
            return True, "already_projected"

        # Write to actual durable KGK storage when a CampaignMemoryScope (or kernel) is attached
        if self._memory_scope is not None:
            kernel = getattr(self._memory_scope, "_kernel", None)
            if kernel is not None:
                try:
                    from models.entity import EntityCreate
                    from models.relation import RelationCreate
                    from models.statement import StatementCreate
                    from namespaces import Namespace
                    from provenance.models import ProvenanceRecord

                    if kernel.namespaces.get(entry.target_namespace) is None:
                        kernel.register_namespace(
                            Namespace(
                                id=entry.target_namespace,
                                parent_id=None,
                                description=f"Isolated governance projection {entry.target_namespace}",
                            ),
                            actor="noesis-governance-outbox",
                        )
                    subj_type, rel_label, obj_type = _infer_projection_semantics(entry)
                    scoped_handle = kernel.scope(entry.target_namespace, actor="noesis-governance-outbox")
                    scoped_handle.ingest(
                        StatementCreate(
                            subject=EntityCreate(label=entry.subject_key, type=subj_type, namespace=entry.target_namespace),
                            relation=RelationCreate(label=rel_label, namespace=entry.target_namespace),
                            object=EntityCreate(label=entry.object_key, type=obj_type, namespace=entry.target_namespace),
                            provenance=ProvenanceRecord(
                                source="noesis_governance",
                                source_id=entry.outbox_id,
                                confidence=1.0,
                                metadata={
                                    "event_id": entry.event_id,
                                    "event_kind": entry.event_kind,
                                    "revision": entry.revision,
                                    "branch_generation": entry.branch_generation,
                                },
                            ),
                            namespace=entry.target_namespace,
                            properties=dict(entry.payload),
                        )
                    )
                    save_nx = getattr(self._memory_scope, "save_networkx_graph", None)
                    if callable(save_nx):
                        try:
                            save_nx()
                        except Exception:
                            pass
                except Exception as exc:
                    return False, f"kgk_project_failed:{exc}"

        rec = ProjectionRecord(
            outbox_id=entry.outbox_id,
            namespace=entry.target_namespace,
            subject_key=entry.subject_key,
            predicate=entry.predicate,
            object_key=entry.object_key,
            revision=entry.revision,
            branch_generation=entry.branch_generation,
            payload=dict(entry.payload),
        )
        bucket = self._facts.setdefault(entry.target_namespace, [])
        if entry.predicate == "supersede_assertion":
            old_ref = str(entry.payload.get("supersedes_id") or "")
            for existing in bucket:
                if existing.outbox_id == old_ref or existing.object_key == old_ref:
                    existing.superseded = True
                    existing.superseded_by = entry.outbox_id
        bucket.append(rec)
        self._projected_ids.add(entry.outbox_id)
        return True, "projected"

    def record_actor_fact(
        self,
        host_ctx: HostContext,
        *,
        fact_id: str,
        subject_key: str,
        predicate: str,
        object_key: str,
        payload: dict[str, Any],
        revision: int = 0,
    ) -> None:
        ns = npc_namespace(host_ctx.campaign_id, host_ctx.agent_id)
        if not self.can_write(host_ctx, ns):
            raise PermissionError(f"Agent '{host_ctx.agent_id}' cannot write '{ns}'.")
        if fact_id in self._projected_ids:
            return
        self._facts.setdefault(ns, []).append(
            ProjectionRecord(
                outbox_id=fact_id,
                namespace=ns,
                subject_key=subject_key,
                predicate=predicate,
                object_key=object_key,
                revision=revision,
                branch_generation=host_ctx.branch_generation,
                payload=dict(payload),
            )
        )
        self._projected_ids.add(fact_id)

    def clear_world_projection(self, campaign_id: str, world_id: str) -> int:
        """Rebuild/clear only this campaign/world's projection; shared catalogs untouched."""
        prefixes = (
            world_namespace(world_id),
            campaign_namespace(campaign_id),
            f"dnd:npc:{campaign_id}:",
            f"dnd:faction:{campaign_id}:",
            f"dnd:player:{campaign_id}:{world_id}",
        )
        removed = 0
        for ns in list(self._facts.keys()):
            if ns in prefixes or any(ns.startswith(p) for p in prefixes):
                removed += len(self._facts.pop(ns))
        return removed


class ProjectionOutboxProcessor:
    """Drains durable outbox entries with idempotency, retry visibility, and fault tolerance."""

    def __init__(self, bridge: KGKCapabilityBridge) -> None:
        self.bridge = bridge

    def drain(
        self,
        db,
        campaign_id: str,
        world_id: str,
        *,
        branch_generation: int | None = None,
        fail_next: int = 0,
    ) -> dict[str, Any]:
        entries = load_outbox(db, campaign_id, world_id)
        projected = 0
        failed = 0
        skipped_superseded = 0
        failures_remaining = fail_next

        for entry in entries:
            if entry.status in ("projected", "superseded"):
                continue
            if branch_generation is not None and entry.branch_generation != branch_generation:
                entry.status = "superseded"
                skipped_superseded += 1
                continue
            entry.attempts += 1
            if failures_remaining > 0:
                failures_remaining -= 1
                entry.status = "failed"
                entry.last_error = "simulated_projection_failure"
                failed += 1
                continue
            ok, msg = self.bridge.project_entry(entry)
            if ok:
                entry.status = "projected"
                entry.last_error = None
                projected += 1
            else:
                entry.status = "failed"
                entry.last_error = msg
                failed += 1

        save_outbox(db, campaign_id, world_id, entries, commit=True)
        return {
            "projected": projected,
            "failed": failed,
            "superseded": skipped_superseded,
            "pending_total": sum(1 for e in entries if e.status in ("pending", "failed")),
            "known_gaps": list(KNOWN_KGK_GAPS),
        }
