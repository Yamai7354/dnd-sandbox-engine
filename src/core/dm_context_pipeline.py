"""MAR ContextPipeline wiring for the D&D DM turn.

Each piece of DM grounding is a named ``agent_runtime.context.ContextProvider``
so context layers stay modular, priority-ordered, and carry explicit provenance.
"""

from __future__ import annotations

from collections.abc import Sequence

from agent_runtime.context.fragment import ContextFragment
from agent_runtime.context.pipeline import ContextPipeline
from agent_runtime.context.registry import ContextProviderRegistry
from agent_runtime.contracts import RunContext


class _CampaignStateProvider:
    async def provide(self, *, context: RunContext) -> Sequence[ContextFragment]:
        snapshot = str(context.request.metadata.get("state_snapshot", "")).strip()
        if not snapshot:
            return ()
        return (
            ContextFragment(
                source="campaign_state",
                kind="state",
                priority=10,
                content=f"### LIVE CAMPAIGN STATE\n{snapshot}",
            ),
        )


class _DirectorNotesProvider:
    async def provide(self, *, context: RunContext) -> Sequence[ContextFragment]:
        notes = str(context.request.metadata.get("director_notes", "")).strip()
        if not notes:
            return ()
        return (
            ContextFragment(
                source="director_notes",
                kind="plan",
                priority=15,
                content=f"### DIRECTOR'S NOTEBOOK (PRIVATE)\n{notes}",
            ),
        )


class _RecalledMemoryProvider:
    async def provide(self, *, context: RunContext) -> Sequence[ContextFragment]:
        snippets = context.request.metadata.get("recalled_snippets") or []
        clean = [str(s).strip() for s in snippets if str(s).strip()]
        if not clean:
            return ()
        return (
            ContextFragment(
                source="recalled_memory",
                kind="memory",
                priority=20,
                content="### RELEVANT MEMORY & LORE\n" + "\n".join(f"- {s}" for s in clean),
            ),
        )


class _RecentHistoryProvider:
    async def provide(self, *, context: RunContext) -> Sequence[ContextFragment]:
        history = str(context.request.metadata.get("history_text", "")).strip()
        if not history:
            return ()
        return (
            ContextFragment(
                source="recent_history",
                kind="conversation",
                priority=30,
                content=f"### RECENT EXCHANGES\n{history}",
            ),
        )


class _PlayerTurnProvider:
    async def provide(self, *, context: RunContext) -> Sequence[ContextFragment]:
        meta = context.request.metadata
        intent = str(meta.get("intent", "roleplay"))
        roll_summary = str(meta.get("roll_summary", "")).strip()
        player_input = str(context.request.input or meta.get("player_input", "")).strip()

        parts = [f"### PLAYER INTENT (hint): {intent}"]
        if roll_summary:
            parts.append(
                f"### SERVER-ROLLED OUTCOME (BINDING — honor this result exactly)\n{roll_summary}"
            )
        parts.append(f"### PLAYER ACTION\n{player_input}")
        parts.append("Narrate what happens next. Acknowledge any recent roll, loot, rest, or state change.")
        return (
            ContextFragment(
                source="player_turn",
                kind="turn",
                priority=40,
                content="\n\n".join(parts),
            ),
        )


DM_PROVIDER_ORDER = (
    "campaign_state",
    "director_notes",
    "recalled_memory",
    "recent_history",
    "player_turn",
)


def build_dm_context_pipeline() -> ContextPipeline:
    """Create a MAR ``ContextPipeline`` registered with the D&D DM providers."""
    registry = ContextProviderRegistry()
    registry.register("campaign_state", _CampaignStateProvider())
    registry.register("director_notes", _DirectorNotesProvider())
    registry.register("recalled_memory", _RecalledMemoryProvider())
    registry.register("recent_history", _RecentHistoryProvider())
    registry.register("player_turn", _PlayerTurnProvider())
    return ContextPipeline(registry=registry)
