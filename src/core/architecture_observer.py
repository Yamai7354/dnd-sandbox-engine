"""Observed execution paths for the architecture inspector (no simulation writes).

Only instrumented checkpoints count as evidence. Statically reviewed gaps are
separate from execution status; a configured subsystem is not a ran subsystem.
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any

from .diagnostics import trace_store

_ACTIVE: ContextVar[str | None] = ContextVar("architecture_trace", default=None)
TRACE_KIND = "architecture_path"

# Path IDs are stable and independent of URL parameters or player prose.
PATHS = {
    "dm_turn_stream": ("freeform", "Freeform turn"),
    "scene_interact": ("structured", "Structured scene action"),
    "travel_to_location": ("travel", "Travel"),
    "wait_world_time": ("wait", "Explicit world-time advance"),
    "rest_party": ("rest", "Rest"),
    "resolve_encounter_route": ("encounter", "Encounter resolution"),
    "intervene_faction": ("intervention", "Faction intervention"),
}


def observe(stage: str, *, status: str = "ok", **detail: Any) -> None:
    """Attach a checkpoint to the request-local trace; outside a traced path is a no-op."""
    tid = _ACTIVE.get()
    if tid:
        trace_store.pin(tid, f"arch:{stage}", status=status, detail=detail)


def begin(path: str, label: str, *, campaign_id: str, world_id: str, branch: int, revision: int, world_time: int):
    tid = trace_store.start_trace(kind=TRACE_KIND, label=label, campaign_id=campaign_id, world_id=world_id,
                                 metadata={"path": path, "branch_generation": branch, "revision_before": revision, "world_time_before": world_time})
    return tid, _ACTIVE.set(tid)


def end(tid, token, *, status: str, **metadata):
    try:
        trace_store.finish_trace(tid, status=status, metadata=metadata)
    finally:
        _ACTIVE.reset(token)


STAGES = [
    ("request", "Request received", "FastAPI route; no canonical mutation implied"),
    ("action_resolution", "Player action resolution", "Explicit visible action or known route, clarification, or narrative fallback"),
    ("intent", "Intent & decision gates", "DMPipelineV2.assess_turn / server-owned check"),
    ("recall", "Context recall", "Scoped memory, KG, local context and re-ranking"),
    ("narration", "Narration", "DMPipelineV2.stream_turn; provisional output"),
    ("action", "Mechanical action", "Validated structured interaction / travel / rest"),
    ("clock", "World clock", "advance_world_time; staged until canonical commit"),
    ("events", "Scheduled events", "Due events resolved within the tick budget"),
    ("npc_policy", "Baseline NPC policy", "Mutates only when baseline owns actors; otherwise skipped"),
    ("factions", "Baseline faction operations", "Shared operation step; only when baseline owns factions"),
    ("ecology", "Ecology", "Hourly population/food/behavior intervals"),
    ("creature_lifecycle", "Population to individual lifecycle", "Bounded local materialization, anonymous population, and retired individuals"),
    ("clocks_quests", "Threats & quests", "Triggered clocks and expiry"),
    ("commit", "Canonical commit", "SQLite revision commit; world state now authoritative"),
    ("postcommit", "Durable postcommit work", "Scoped persisted jobs, completion and retry status"),
    ("memory_admission", "Memory admission", "Three-state episodic admission"),
    ("memory_projection", "Narrative memory projection", "KG and vector indexing after commit"),
    ("governance", "Governance dispatch", "Committed-event runtime; switch-aware"),
    ("authority", "Autonomous decision authority", "One owner per domain, actor slot cap and availability"),
    ("causal_distribution", "Causal event distribution", "Committed event ledger, recipient boundaries, shared tick budget"),
    ("cognition", "Subjective cognition", "Perception, beliefs, pressure and tiers"),
    ("scheduler", "Agent scheduler", "Queued, selected and deferred actor/domain jobs"),
    ("policy_comparison", "Read-only policy comparison", "Baseline counterfactual vs governed decision and gateway outcome"),
    ("reasoning", "Actor/domain reasoning", "Deterministic and optional model decisions"),
    ("gateway", "MAR / transaction gateway", "Typed proposal acceptance/rejection"),
    ("outbox", "Governed KG projection", "Durable outbox drain; separate from narrative memory"),
    ("response", "Response completed", "HTTP/SSE transport completion; not proof of canonical commit"),
]

# Reviewed call paths, not inferred runtime edges. Values are ordered checkpoints
# expected on a successful non-duplicate execution (optional stages can be skipped).
TICK = ["clock", "events", "npc_policy", "factions", "ecology", "clocks_quests", "creature_lifecycle"]
GOV = ["governance", "authority", "causal_distribution", "cognition", "scheduler", "policy_comparison", "reasoning", "gateway", "outbox"]
EXPECTED = {
    "freeform": ["request", "action_resolution", "intent", "recall", "narration", *TICK, "commit", "memory_admission", "memory_projection", *GOV, "response"],
    "freeform_mechanical": ["request", "action_resolution", "action", *TICK, "commit", *GOV, "response"],
    "freeform_clarification": ["request", "action_resolution", "response"],
    "structured": ["request", "action", *TICK, "commit", *GOV, "response"],
    "travel": ["request", "action", *TICK, "commit", *GOV, "response"],
    "wait": ["request", *TICK, "commit", *GOV, "response"],
    "rest": ["request", "action", *TICK, "commit", *GOV, "response"],
    "encounter": ["request", "action", "commit", *GOV, "response"],
    "intervention": ["request", "commit", *GOV, "response"],
}

GAPS = [
    {"id":"dual_actor_policy", "severity":"major", "title":"Two NPC decision systems", "evidence":"Gameplay selects one owner; governed decisions share the mechanical action handler, with per-time actor guard and read-only baseline comparison.", "status":"remediated"},
    {"id":"dual_faction_policy", "severity":"major", "title":"Two faction mutation paths", "evidence":"Gameplay selects one owner and both paths share the resource-charging, one-step-per-faction operation rule.", "status":"remediated"},
    {"id":"population_actor_gap", "severity":"major", "title":"Population ecology is not individual creature cognition", "evidence":"Local members now materialize from the canonical habitat ledger, with linked health, individual profiles, encounter reactions, and scarcity retirement.", "status":"remediated"},
    {"id":"offline_clock", "severity":"limitation", "title":"No independent wall-clock simulation", "evidence":"Time advances through game actions or explicit wait; diagnostics polling is read-only. No background world clock is wired.", "status":"open"},
    {"id":"freeform_actions", "severity":"major", "title":"Explicit chat actions share the mechanical executor", "evidence":"Visible affordances and known travel routes use the same locked transactions as buttons; unknown/ambiguous explicit targets clarify. Unrecognized prose remains narrative, not arbitrary executable action.", "status":"remediated"},
    {"id":"postcommit_recovery", "severity":"major", "title":"Postcommit continuation recovery", "evidence":"Atomic enqueue, durable admission/projection, selected governance batch and proposal checkpoints, explicit retry; old branches never resume. Optional unavailable vector service is reported separately.", "status":"remediated"},
    {"id":"resolved_event_propagation", "severity":"major", "title":"Resolved world events reach situated recipients", "evidence":"Re-run: two local NPCs perceived the flood in both worlds, a causal flood story thread appeared, no generic wait stories. Branch-scoped event ledger captures actual tick/gateway facts and one shared scheduler batch; hidden and distant evidence checked.", "status":"remediated"},
    {"id":"encounter_time", "severity":"limitation", "title":"Standalone encounter resolution does not advance time", "evidence":"The encounter route commits rewards, vitals and governance without a world tick; encounter duration is not defined.", "status":"open"},
    {"id":"freeform_time", "severity":"major", "title":"Freeform turns did not tick the living world", "evidence":"Shared advance_world_time is now invoked before the freeform canonical commit; OOC turns skip elapsed time.", "status":"remediated"},
    {"id":"rest_dispatch", "severity":"major", "title":"Rest did not dispatch governance", "evidence":"Rest now dispatches a committed event after the canonical tick and save.", "status":"remediated"},
    {"id":"ecology_backlog", "severity":"major", "title":"Large time jumps dropped ecology work", "evidence":"Bounded hourly processing now retains its processed interval; unprocessed intervals remain visible as backlog.", "status":"remediated"},
]


def architecture_snapshot(*, campaign_id: str, world_id: str, branch: int, revision: int, world_time: int, limit: int = 40):
    traces = trace_store.architecture_traces(campaign_id=campaign_id, world_id=world_id, limit=limit)
    current = [t for t in traces if t.get("metadata", {}).get("branch_generation") == branch]
    evidence = {}
    for t in current:  # newest first; latest observation for each stage
        for a in reversed(t.get("anchors", [])):
            stage = a["anchor"].removeprefix("arch:")
            evidence.setdefault(stage, {"trace_id":t["trace_id"], "status":a["status"], "path":t["metadata"]["path"], "ts":a["ts"]})
    return {"scope":{"campaign_id":campaign_id,"world_id":world_id,"branch_generation":branch,"revision":revision,"world_time":world_time},
            "stages":[{"id":s,"label":label,"source":source,"latest_observation":evidence.get(s)} for s,label,source in STAGES],
            "paths":EXPECTED,"traces":traces,"audit_gaps":GAPS,
            "coverage_note":"Retained traces for this world only. Current-branch observations are not proof of complete integration. Missing checkpoint = not observed, not a failure or a success."}
