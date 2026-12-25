"""Story Director — Living-world genesis & off-screen DM planning layer.

Instead of relying on static pre-built world maps, the Story Director:
1. Runs a single **Genesis Pass** at campaign start (``POST /api/v2/dm/start``)
   to create an immediate starting region, factions, NPCs, secrets, main story
   arc, side/faction hooks, and starting threat/faction clocks — persisted both
   in campaign state and as ``KGEdgeContract`` nodes under ``dnd:world:<id>``.
2. Runs a lightweight **Director Pass** between turns (gated by turn interval
   or major intents like travel/combat) to update hidden DM notes, plant
   foreshadowing seeds, react to player choices, and tick off-screen clocks.
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from .campaign_state import DynamicClock
from .game_persistence import _load as load_state, _upsert as save_state
from .llm_client import ModelRouter
from .memory.contracts import KGEdgeContract, NodeType, RelationType, world_namespace
from .ruleset import RuleSet

_DIRECTOR_NOTES_KEY = "dm_director_notes"
_REPLAN_INTENTS = frozenset({"travel", "combat"})
_DEFAULT_REPLAN_INTERVAL = 3


def _slug(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", (raw or "item").strip()).strip("-").lower()
    return cleaned or "item"


def _parse_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}
    return {}


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------


class StoryLocation(BaseModel):
    name: str
    kind: str = "settlement"
    description: str = ""
    secret: str = ""
    connected_to: list[str] = Field(default_factory=list)


class StoryFaction(BaseModel):
    name: str
    goal: str = ""
    secret: str = ""
    threat_if_ignored: str = ""
    standing: int = 0


class StoryNPC(BaseModel):
    name: str
    role: str = ""
    location: str = ""
    faction: str = ""
    motive: str = ""
    secret: str = ""


class StoryQuest(BaseModel):
    title: str
    kind: Literal["story", "side", "faction"] = "story"
    summary: str = ""
    hook: str = ""
    stakes: str = ""
    status: str = "active"


class DirectorNotes(BaseModel):
    """Hidden DM notebook injected privately into the DM context pipeline."""

    premise: str = ""
    current_arc: str = ""
    starting_location: str = ""
    locations: list[StoryLocation] = Field(default_factory=list)
    factions: list[StoryFaction] = Field(default_factory=list)
    npcs: list[StoryNPC] = Field(default_factory=list)
    quests: list[StoryQuest] = Field(default_factory=list)
    active_threads: list[str] = Field(default_factory=list)
    foreshadowing: list[str] = Field(default_factory=list)
    next_beats: list[str] = Field(default_factory=list)
    secret_twists: list[str] = Field(default_factory=list)
    chapter_summaries: list[str] = Field(default_factory=list)
    campaign_arc_recap: str = ""
    compacted_episode_ids: list[str] = Field(default_factory=list)
    turn_counter: int = 0
    last_planned_turn: int = 0


# ---------------------------------------------------------------------------
# Persistence & Prompt Formatting
# ---------------------------------------------------------------------------


def load_director_notes(db) -> DirectorNotes | None:
    raw = load_state(db, _DIRECTOR_NOTES_KEY)
    if not isinstance(raw, dict) or not raw:
        return None
    try:
        return DirectorNotes.model_validate(raw)
    except Exception:
        return None


def save_director_notes(db, notes: DirectorNotes) -> None:
    save_state(db, _DIRECTOR_NOTES_KEY, notes.model_dump())


def should_replan_director(
    notes: DirectorNotes | None,
    *,
    intent: str,
    interval: int = _DEFAULT_REPLAN_INTERVAL,
) -> bool:
    """Decide cheaply whether to run the off-screen Director pass this turn."""
    if notes is None:
        return False
    if intent in _REPLAN_INTENTS:
        return True
    return (notes.turn_counter - notes.last_planned_turn) >= max(1, interval)


def format_director_notes_for_prompt(notes: DirectorNotes | None) -> str:
    """Render compact private DM planning notes for the MAR ContextPipeline."""
    if notes is None:
        return ""
    lines: list[str] = [
        "(PRIVATE DM NOTES — never reveal secrets directly; foreshadow and react through play.)"
    ]
    if notes.premise:
        lines.append(f"Premise: {notes.premise}")
    if notes.current_arc:
        lines.append(f"Main Arc: {notes.current_arc}")
    if notes.factions:
        lines.append(
            "Factions:\n"
            + "\n".join(
                f"- {f.name}: goal={f.goal} | secret={f.secret} | if ignored={f.threat_if_ignored}"
                for f in notes.factions[:4]
            )
        )
    if notes.npcs:
        lines.append(
            "Key NPCs:\n"
            + "\n".join(
                f"- {n.name} ({n.role}, {n.location}): motive={n.motive} | secret={n.secret}"
                for n in notes.npcs[:6]
            )
        )
    if notes.quests:
        lines.append(
            "Arcs & Hooks:\n"
            + "\n".join(
                f"- [{q.kind.upper()}] {q.title} ({q.status}): {q.summary} | stakes={q.stakes}"
                for q in notes.quests[:5]
            )
        )
    if notes.campaign_arc_recap:
        lines.append(f"Earlier Campaign Recap:\n{notes.campaign_arc_recap}")
    if notes.chapter_summaries:
        lines.append(
            "Chapter Digests (older compacted episodes):\n"
            + "\n".join(f"- Ch.{i + 1}: {s}" for i, s in enumerate(notes.chapter_summaries[-12:]))
        )
    if notes.active_threads:
        lines.append("Active Threads:\n" + "\n".join(f"- {t}" for t in notes.active_threads[:5]))
    if notes.foreshadowing:
        lines.append("Foreshadowing To Weave In:\n" + "\n".join(f"- {f}" for f in notes.foreshadowing[:4]))
    if notes.next_beats:
        lines.append("Upcoming Beats (adapt to player choices):\n" + "\n".join(f"- {b}" for b in notes.next_beats[:4]))
    if notes.secret_twists:
        lines.append("Hidden Twists:\n" + "\n".join(f"- {s}" for s in notes.secret_twists[:3]))
    return "\n".join(lines)


def format_scratchpad_for_prompt(
    notes: DirectorNotes | None,
    local_ctx: dict[str, list[str]] | None = None,
) -> str:
    """Lean DM scratchpad + ONLY locally relevant graph entities.

    Replaces dumping the entire 16 KB ``dm_director_notes`` JSON blob every turn.
    """
    if notes is None and not local_ctx:
        return ""
    lines: list[str] = [
        "(PRIVATE DM SCRATCHPAD — reveal secrets through play, never dump them verbatim.)"
    ]
    if notes is not None:
        if notes.current_arc:
            lines.append(f"Main Arc: {notes.current_arc}")
        if notes.campaign_arc_recap:
            lines.append(f"Earlier Campaign Recap:\n{notes.campaign_arc_recap}")
        if notes.chapter_summaries:
            lines.append(
                "Relevant Chapters:\n"
                + "\n".join(f"- Ch.{i + 1}: {s}" for i, s in enumerate(notes.chapter_summaries[-4:]))
            )
    if local_ctx:
        if local_ctx.get("location_lines"):
            lines.append("Current Location:\n" + "\n".join(f"- {x}" for x in local_ctx["location_lines"]))
        if local_ctx.get("npc_lines"):
            lines.append("NPCs Here / Mentioned:\n" + "\n".join(f"- {x}" for x in local_ctx["npc_lines"]))
        if local_ctx.get("faction_lines"):
            lines.append("Relevant Factions:\n" + "\n".join(f"- {x}" for x in local_ctx["faction_lines"]))
        if local_ctx.get("quest_lines"):
            lines.append("Relevant Quests:\n" + "\n".join(f"- {x}" for x in local_ctx["quest_lines"]))
    if notes is not None:
        if notes.active_threads:
            lines.append("Active Threads:\n" + "\n".join(f"- {t}" for t in notes.active_threads[:4]))
        if notes.foreshadowing:
            lines.append("Foreshadowing:\n" + "\n".join(f"- {f}" for f in notes.foreshadowing[:3]))
        if notes.next_beats:
            lines.append("Planned Beats:\n" + "\n".join(f"- {b}" for b in notes.next_beats[:3]))
        if notes.secret_twists:
            lines.append("Hidden Twists:\n" + "\n".join(f"- {s}" for s in notes.secret_twists[:3]))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Knowledge Graph Projection
# ---------------------------------------------------------------------------


def director_notes_to_edges(notes: DirectorNotes, *, world_id: str = "default") -> list[KGEdgeContract]:
    """Convert generated world entities into validated ``KGEdgeContract`` items."""
    w_ns = world_namespace(world_id)
    edges: list[KGEdgeContract] = []

    def _edge(
        s_key: str,
        s_label: str,
        s_type: NodeType,
        rel: RelationType,
        o_key: str,
        o_label: str,
        o_type: NodeType,
        props: dict[str, Any] | None = None,
    ) -> KGEdgeContract:
        return KGEdgeContract(
            subject_key=s_key,
            subject_label=s_label[:160],
            subject_type=s_type,
            relation=rel,
            object_key=o_key,
            object_label=o_label[:160],
            object_type=o_type,
            namespace=w_ns,
            source_document="story_director",
            properties=props or {},
        )

    for loc in notes.locations:
        edges.append(
            _edge(
                f"world:{world_id}",
                f"World: {world_id}",
                NodeType.WORLD,
                RelationType.HAS_LORE,
                f"loc:{_slug(loc.name)}",
                loc.name,
                NodeType.CATEGORY,
                {"name": loc.name, "kind": loc.kind, "description": loc.description, "secret": loc.secret, "connected_to": loc.connected_to},
            )
        )

    for fac in notes.factions:
        edges.append(
            _edge(
                f"cat:{world_id}:factions",
                "Factions",
                NodeType.CATEGORY,
                RelationType.HAS_FACTION,
                f"faction:{_slug(fac.name)}",
                fac.name,
                NodeType.FACTION,
                fac.model_dump(),
            )
        )

    for npc in notes.npcs:
        edges.append(
            _edge(
                f"cat:{world_id}:npcs",
                "NPCs",
                NodeType.CATEGORY,
                RelationType.HAS_NPC,
                f"npc:{_slug(npc.name)}",
                npc.name,
                NodeType.NPC,
                npc.model_dump(),
            )
        )
        if npc.faction:
            edges.append(
                _edge(
                    f"npc:{_slug(npc.name)}",
                    npc.name,
                    NodeType.NPC,
                    RelationType.MEMBER_OF,
                    f"faction:{_slug(npc.faction)}",
                    npc.faction,
                    NodeType.FACTION,
                )
            )

    for q in notes.quests:
        parent_key = f"cat:{world_id}:quests:{q.kind}"
        parent_label = f"{q.kind.title()} Quests"
        edges.append(
            _edge(
                parent_key,
                parent_label,
                NodeType.CATEGORY,
                RelationType.HAS_QUEST,
                f"quest:{q.kind}:{_slug(q.title)}",
                q.title,
                NodeType.QUEST,
                q.model_dump(),
            )
        )
    return edges


# ---------------------------------------------------------------------------
# LLM Passes
# ---------------------------------------------------------------------------


async def generate_world_blueprint(
    llm_router: ModelRouter,
    *,
    ruleset: RuleSet,
    world_idea: str = "",
    character_summary: str = "",
    catalog_hints: list[str] | None = None,
) -> tuple[DirectorNotes, list[DynamicClock]]:
    """Session Zero Genesis Pass: build the immediate starting region and main arc."""
    hints_block = ""
    if catalog_hints:
        hints_block = "Available catalog monsters/items to weave in naturally:\n- " + "\n- ".join(catalog_hints[:12])

    prompt = (
        "Design a tight, unforgettable starting campaign blueprint focused IMMEDIATELY around the player. "
        "No bloated continents — just 1 starting hub + 2–3 nearby locations, 2–3 factions with competing goals "
        "and secrets, 3–4 vivid NPCs, 1 main story quest + 1–2 side/faction hooks, and 2 off-screen clocks.\n\n"
        "Return ONLY valid JSON with this exact shape:\n"
        "{\n"
        '  "premise": "1-2 sentences",\n'
        '  "current_arc": "1 sentence main story tension",\n'
        '  "starting_location": "Name of starting hub",\n'
        '  "locations": [{"name":"","kind":"hub|dungeon|wilds|landmark","description":"","secret":"","connected_to":[]}],\n'
        '  "factions": [{"name":"","goal":"","secret":"","threat_if_ignored":""}],\n'
        '  "npcs": [{"name":"","role":"","location":"","faction":"","motive":"","secret":""}],\n'
        '  "quests": [{"title":"","kind":"story|side|faction","summary":"","hook":"","stakes":""}],\n'
        '  "active_threads": [""],\n'
        '  "foreshadowing": [""],\n'
        '  "next_beats": [""],\n'
        '  "secret_twists": [""],\n'
        '  "clocks": [{"label":"","segments":6,"kind":"threat|faction|mystery","consequence":"","hidden":true}]\n'
        "}\n\n"
        f"Genre / Style: {ruleset.genre} | {ruleset.voice.prose_style}\n"
        f"World Idea: {world_idea or ruleset.genre}\n"
        f"Player: {character_summary or 'New adventurer'}\n"
        f"{hints_block}"
    )
    raw = await llm_router.generate_text(
        prompt,
        task_type="helper",
        system_prompt="You are a master tabletop narrative designer. Output strict JSON only.",
    )
    data = _parse_json_object(raw)
    if not data:
        return DirectorNotes(premise=world_idea or ruleset.genre), []

    clocks_raw = data.pop("clocks", None) or []
    notes = DirectorNotes(
        premise=str(data.get("premise", "")),
        current_arc=str(data.get("current_arc", "")),
        starting_location=str(data.get("starting_location", "")),
        locations=[StoryLocation.model_validate(x) for x in (data.get("locations") or []) if isinstance(x, dict)],
        factions=[StoryFaction.model_validate(x) for x in (data.get("factions") or []) if isinstance(x, dict)],
        npcs=[StoryNPC.model_validate(x) for x in (data.get("npcs") or []) if isinstance(x, dict)],
        quests=[StoryQuest.model_validate(x) for x in (data.get("quests") or []) if isinstance(x, dict)],
        active_threads=[str(x) for x in (data.get("active_threads") or []) if str(x).strip()],
        foreshadowing=[str(x) for x in (data.get("foreshadowing") or []) if str(x).strip()],
        next_beats=[str(x) for x in (data.get("next_beats") or []) if str(x).strip()],
        secret_twists=[str(x) for x in (data.get("secret_twists") or []) if str(x).strip()],
        turn_counter=0,
        last_planned_turn=0,
    )
    clocks: list[DynamicClock] = []
    for c in clocks_raw[:3]:
        if not isinstance(c, dict) or not c.get("label"):
            continue
        kind = c.get("kind") if c.get("kind") in ("threat", "faction", "quest", "mystery") else "threat"
        segs = int(c.get("segments") or 6)
        segs = max(2, min(12, segs))
        clocks.append(
            DynamicClock(
                label=str(c["label"])[:80],
                segments=segs,
                kind=kind,
                consequence=str(c.get("consequence", ""))[:200],
                hidden=bool(c.get("hidden", True)),
            )
        )
    return notes, clocks


def format_reflection_context(reflection: dict[str, Any] | None) -> str:
    """Format three-state episodes + visited locations for the Story Director to reflect on."""
    if not reflection:
        return ""
    locs = [str(x) for x in (reflection.get("visited_locations") or []) if str(x).strip()]
    episodes = reflection.get("episodes") or []
    if not locs and not episodes:
        return ""
    parts: list[str] = []
    if locs:
        parts.append("Visited Locations (in order): " + " -> ".join(locs))
    if episodes:
        ep_lines: list[str] = []
        for ep in episodes[-8:]:
            loc = f"[{ep['location']}] " if ep.get("location") else ""
            c = ep.get("content", "")
            e = ep.get("experience", "")
            p = ep.get("perspective", "")
            line = f"- {loc}{ep.get('episode_id', '')}: CONTENT={c}"
            if e:
                line += f" | EXPERIENCE={e}"
            if p:
                line += f" | PERSPECTIVE={p}"
            ep_lines.append(line)
        parts.append("Recent Promoted Episodes (reflect — avoid repeating beats):\n" + "\n".join(ep_lines))
    return "\n".join(parts)


async def advance_director_plan(
    llm_router: ModelRouter,
    *,
    notes: DirectorNotes,
    clocks: list[DynamicClock],
    recent_history: str,
    player_input: str,
    dm_reply: str,
    ruleset: RuleSet,
    reflection: dict[str, Any] | None = None,
) -> tuple[DirectorNotes, list[str]]:
    """Off-screen planner pass: reflect on three-state episodes, update notes & tick clocks.

    Returns ``(updated_notes, clock_labels_or_ids_to_tick)``.
    """
    active_clocks = [c for c in clocks if not c.completed]
    clock_lines = "\n".join(f"- {c.id}: {c.label} ({c.filled}/{c.segments}, {c.kind})" for c in active_clocks)
    reflection_block = format_reflection_context(reflection)
    prompt = (
        "You are the hidden Showrunner / Director behind a living tabletop RPG. "
        "Reflect on what has ALREADY been tried (promoted episodes), where the party has been, "
        "what worked emotionally, and what new move or twist to plant next without repeating beats.\n\n"
        "Return ONLY valid JSON with:\n"
        "{\n"
        '  "active_threads": ["short updated threads (max 5)"],\n'
        '  "foreshadowing": ["subtle clues to drop next (max 4)"],\n'
        '  "next_beats": ["likely next scenes/twists (max 4)"],\n'
        '  "secret_twists": ["updated hidden twists (max 3)"],\n'
        '  "tick_clock_ids": ["IDs of clocks that should advance by 1 segment this turn, if genuinely earned (max 1-2)"]\n'
        "}\n\n"
        f"Tone / Style: {ruleset.voice.prose_style}\n"
        f"Current Arc: {notes.current_arc}\n"
        f"Active Clocks:\n{clock_lines or '(none)'}\n\n"
        + (f"{reflection_block}\n\n" if reflection_block else "")
        + f"Recent Exchanges:\n{recent_history[-1400:]}\n\n"
        f"Latest Player Action: {player_input}\n"
        f"Latest DM Narration: {dm_reply[:600]}"
    )
    raw = await llm_router.generate_text(
        prompt,
        task_type="helper",
        system_prompt="Output strict JSON only. Be concise and sharp.",
    )
    data = _parse_json_object(raw)
    if not data:
        notes.last_planned_turn = notes.turn_counter
        return notes, []

    for field, cap in (
        ("active_threads", 5),
        ("foreshadowing", 4),
        ("next_beats", 4),
        ("secret_twists", 3),
    ):
        val = data.get(field)
        if isinstance(val, list) and val:
            setattr(notes, field, [str(x).strip() for x in val if str(x).strip()][:cap])

    notes.last_planned_turn = notes.turn_counter
    tick_ids = [str(x).strip() for x in (data.get("tick_clock_ids") or []) if str(x).strip()][:2]
    return notes, tick_ids


async def compact_old_episodes(
    llm_router: ModelRouter,
    *,
    notes: DirectorNotes,
    episodes: list[dict[str, Any]],
    keep_recent: int = 6,
    min_batch: int = 4,
    max_chapters: int = 12,
) -> tuple[DirectorNotes, bool]:
    """Non-destructively roll older promoted episodes into bounded chapter digests.

    Raw episodes stay untouched in ``kgk.db`` as permanent history; only the
    Director's active context compacts so 500-turn campaigns stay sharp.
    """
    compacted_set = set(notes.compacted_episode_ids)
    older = episodes[:-keep_recent] if keep_recent > 0 else episodes
    candidates = [
        ep
        for ep in older
        if ep.get("episode_id") and ep["episode_id"] not in compacted_set
    ]
    if len(candidates) < max(1, min_batch):
        return notes, False

    batch = candidates[:10]
    ep_lines = []
    for ep in batch:
        loc = f"[{ep['location']}] " if ep.get("location") else ""
        parts = [f"CONTENT={ep.get('content', '')}"]
        if ep.get("perspective"):
            parts.append(f"MEANING={ep['perspective']}")
        ep_lines.append(f"- {loc}" + " | ".join(parts))

    prompt = (
        "Summarize these completed tabletop RPG episodes into ONE tight chapter digest "
        "(2–4 crisp sentences). Preserve key names, locations, promises, betrayals, loot, "
        "and unresolved hooks. No bullet list, no preamble.\n\n"
        + "\n".join(ep_lines)
    )
    digest = (
        await llm_router.generate_text(
            prompt,
            task_type="helper",
            system_prompt="You are a concise campaign chronicler.",
        )
    ).strip()
    if not digest:
        return notes, False

    notes.chapter_summaries.append(" ".join(digest.split())[:600])
    notes.compacted_episode_ids.extend(ep["episode_id"] for ep in batch)

    # Keep total chapter digests strictly bounded forever
    while len(notes.chapter_summaries) > max_chapters:
        oldest = notes.chapter_summaries.pop(0)
        combined = f"{notes.campaign_arc_recap} {oldest}".strip()
        notes.campaign_arc_recap = combined[-1200:]

    return notes, True
