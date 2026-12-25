"""Genre-agnostic World Generator — build ANY setting from scratch.

Handles conventional fantasy *or* completely unconventional worlds (space opera,
cyberpunk heist, underwater ruins, western horror, cozy mystery) by generating:
- A tailored ``RuleSet`` (custom attributes, meters, stakes, prose style)
- Immediate starting region, factions, NPCs, secrets, main arc, side/faction
  hooks (``DirectorNotes``) and starter off-screen ``DynamicClock``s
- Bespoke ``LoreEntry`` records (world rules, tech/magic, threats, items)
- Validated ``KGEdgeContract`` nodes projected into ``dnd:world:<id>``
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from .campaign_state import DynamicClock
from .llm_client import ModelRouter
from .lorebook import LoreEntry
from .memory.contracts import KGEdgeContract, NodeType, RelationType, world_namespace
from .ruleset import AttributeDef, MeterDef, RuleSet, VoiceProfile
from .story_director import (
    DirectorNotes,
    StoryFaction,
    StoryLocation,
    StoryNPC,
    StoryQuest,
    director_notes_to_edges,
)


def _slug(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", (raw or "custom-world").strip()).strip("-").lower()
    return cleaned or "custom-world"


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


class CustomThing(BaseModel):
    name: str
    kind: str = "item"
    description: str = ""
    stats: str = ""


class GeneratedWorld(BaseModel):
    world_id: str
    name: str
    genre: str
    tagline: str = ""
    use_srd_catalog: bool = False
    ruleset: RuleSet
    director_notes: DirectorNotes
    clocks: list[DynamicClock] = Field(default_factory=list)
    lore_entries: list[LoreEntry] = Field(default_factory=list)
    custom_equipment: list[CustomThing] = Field(default_factory=list)
    custom_threats: list[CustomThing] = Field(default_factory=list)

    def to_kg_edges(self) -> list[KGEdgeContract]:
        """Convert the generated world + custom items/threats into ``dnd:world:<id>`` edges."""
        w_ns = world_namespace(self.world_id)
        edges = director_notes_to_edges(self.director_notes, world_id=self.world_id)
        for item in self.custom_equipment:
            edges.append(
                KGEdgeContract(
                    subject_key=f"world:{self.world_id}",
                    subject_label=f"World: {self.name}",
                    subject_type=NodeType.WORLD,
                    relation=RelationType.HAS_LORE,
                    object_key=f"custom_item:{_slug(item.name)}",
                    object_label=item.name[:160],
                    object_type=NodeType.ITEM,
                    namespace=w_ns,
                    source_document="world_generator",
                    properties=item.model_dump(),
                )
            )
        for threat in self.custom_threats:
            edges.append(
                KGEdgeContract(
                    subject_key=f"world:{self.world_id}",
                    subject_label=f"World: {self.name}",
                    subject_type=NodeType.WORLD,
                    relation=RelationType.HAS_LORE,
                    object_key=f"custom_threat:{_slug(threat.name)}",
                    object_label=threat.name[:160],
                    object_type=NodeType.MONSTER,
                    namespace=w_ns,
                    source_document="world_generator",
                    properties=threat.model_dump(),
                )
            )
        return edges


def _build_ruleset(raw_rs: dict[str, Any], *, world_name: str, genre: str, style: str) -> RuleSet:
    core_roll = raw_rs.get("core_roll") if raw_rs.get("core_roll") in ("d20", "2d6", "d100", "diceless") else "d20"
    combat_style = raw_rs.get("combat_style") if raw_rs.get("combat_style") in ("tactical", "theater", "clock") else "theater"
    failure_mode = raw_rs.get("failure_mode") if raw_rs.get("failure_mode") in ("fail_forward", "strict", "story_first") else "fail_forward"
    stakes = raw_rs.get("stakes") if raw_rs.get("stakes") in ("death_saves", "scars", "capture", "plot_armor") else "scars"

    attrs = [
        AttributeDef(
            key=str(a.get("key", "GRIT"))[:10].upper(),
            label=str(a.get("label", a.get("key", "Grit")))[:32],
            description=str(a.get("description", ""))[:120],
        )
        for a in (raw_rs.get("attributes") or [])
        if isinstance(a, dict) and a.get("key")
    ]
    meters = [
        MeterDef(
            key=str(m.get("key", "HP"))[:12].upper(),
            label=str(m.get("label", m.get("key", "Health")))[:32],
            max_value=max(1, int(m.get("max_value") or 100)),
            default_value=max(1, int(m.get("default_value") or m.get("max_value") or 100)),
        )
        for m in (raw_rs.get("meters") or [])
        if isinstance(m, dict) and m.get("key")
    ]
    voice_raw = raw_rs.get("voice") if isinstance(raw_rs.get("voice"), dict) else {}
    voice = VoiceProfile(
        prose_style=str(voice_raw.get("prose_style") or style or "vivid, tight, and reactive")[:200],
        pacing=str(voice_raw.get("pacing") or "brisk — move the scene forward every turn and end on a hook")[:200],
    )
    kwargs: dict[str, Any] = {
        "id": _slug(str(raw_rs.get("id") or world_name)),
        "name": str(raw_rs.get("name") or f"{world_name} Rules")[:80],
        "genre": str(raw_rs.get("genre") or genre)[:60],
        "description": str(raw_rs.get("description") or f"Custom ruleset tailored for {world_name}.")[:240],
        "core_roll": core_roll,
        "combat_style": combat_style,
        "failure_mode": failure_mode,
        "stakes": stakes,
        "voice": voice,
    }
    if attrs:
        kwargs["attributes"] = attrs[:8]
    if meters:
        kwargs["meters"] = meters[:6]
    return RuleSet(**kwargs)


async def generate_full_world(
    llm_router: ModelRouter,
    *,
    concept: str,
    style: str = "",
    world_id: str | None = None,
) -> GeneratedWorld:
    """Create a complete bespoke world package for any genre or concept."""
    prompt = (
        "You are a master tabletop RPG world architect. Design a complete, playable, "
        "genre-authentic starting world from scratch based on the player's concept. "
        "If the concept is sci-fi, noir, horror, cozy, etc., invent matching attributes, "
        "meters, gear, threats, and world rules — do NOT default to medieval swords and goblins.\n\n"
        "Return ONLY valid JSON with this exact shape:\n"
        "{\n"
        '  "name": "World or Station Name",\n'
        '  "genre": "e.g. hard sci-fi mystery",\n'
        '  "tagline": "1 punchy hook sentence",\n'
        '  "use_srd_catalog": false,\n'
        '  "ruleset": {\n'
        '    "name": "Custom Rules Name",\n'
        '    "core_roll": "d20|2d6|d100|diceless",\n'
        '    "combat_style": "tactical|theater|clock",\n'
        '    "failure_mode": "fail_forward|strict|story_first",\n'
        '    "stakes": "death_saves|scars|capture|plot_armor",\n'
        '    "attributes": [{"key":"PILOT","label":"Piloting","description":"..."}],\n'
        '    "meters": [{"key":"O2","label":"Oxygen","max_value":100,"default_value":100}],\n'
        '    "voice": {"prose_style":"...","pacing":"..."}\n'
        "  },\n"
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
        '  "clocks": [{"label":"","segments":6,"kind":"threat|faction|mystery","consequence":"","hidden":true}],\n'
        '  "lore": [{"title":"","content":"","category":"world|faction|npc|location|rule|secret|item","keywords":[""],"pinned":false}],\n'
        '  "custom_equipment": [{"name":"","kind":"weapon|gear|tech","description":"","stats":""}],\n'
        '  "custom_threats": [{"name":"","kind":"creature|drone|hazard","description":"","stats":""}]\n'
        "}\n\n"
        f"Concept: {concept}\n"
        f"Preferred Style / Tone: {style or 'let the concept lead'}"
    )
    raw = await llm_router.generate_text(
        prompt,
        task_type="helper",
        system_prompt="You are a creative tabletop world designer. Output strict JSON only.",
    )
    data = _parse_json_object(raw)
    name = str(data.get("name") or concept[:48] or "Custom World").strip()
    genre = str(data.get("genre") or "custom").strip()
    resolved_id = _slug(world_id or name)
    ruleset = _build_ruleset(
        data.get("ruleset") if isinstance(data.get("ruleset"), dict) else {},
        world_name=name,
        genre=genre,
        style=style,
    )

    notes = DirectorNotes(
        premise=str(data.get("premise") or concept),
        current_arc=str(data.get("current_arc") or ""),
        starting_location=str(data.get("starting_location") or ""),
        locations=[StoryLocation.model_validate(x) for x in (data.get("locations") or []) if isinstance(x, dict)],
        factions=[StoryFaction.model_validate(x) for x in (data.get("factions") or []) if isinstance(x, dict)],
        npcs=[StoryNPC.model_validate(x) for x in (data.get("npcs") or []) if isinstance(x, dict)],
        quests=[StoryQuest.model_validate(x) for x in (data.get("quests") or []) if isinstance(x, dict)],
        active_threads=[str(x) for x in (data.get("active_threads") or []) if str(x).strip()],
        foreshadowing=[str(x) for x in (data.get("foreshadowing") or []) if str(x).strip()],
        next_beats=[str(x) for x in (data.get("next_beats") or []) if str(x).strip()],
        secret_twists=[str(x) for x in (data.get("secret_twists") or []) if str(x).strip()],
    )

    clocks: list[DynamicClock] = []
    for c in (data.get("clocks") or [])[:4]:
        if not isinstance(c, dict) or not c.get("label"):
            continue
        kind = c.get("kind") if c.get("kind") in ("threat", "faction", "quest", "mystery") else "threat"
        segs = max(2, min(12, int(c.get("segments") or 6)))
        clocks.append(
            DynamicClock(
                label=str(c["label"])[:80],
                segments=segs,
                kind=kind,
                consequence=str(c.get("consequence", ""))[:200],
                hidden=bool(c.get("hidden", True)),
            )
        )

    valid_cats = {"world", "faction", "npc", "location", "rule", "secret", "item"}
    lore_entries: list[LoreEntry] = []
    for item in (data.get("lore") or [])[:8]:
        if not isinstance(item, dict) or not item.get("title") or not item.get("content"):
            continue
        cat = item.get("category") if item.get("category") in valid_cats else "world"
        lore_entries.append(
            LoreEntry(
                title=str(item["title"])[:100],
                content=str(item["content"])[:800],
                category=cat,
                keywords=[str(k).strip() for k in (item.get("keywords") or []) if str(k).strip()][:8],
                pinned=bool(item.get("pinned", False)),
            )
        )

    custom_equipment = [
        CustomThing.model_validate(x)
        for x in (data.get("custom_equipment") or [])[:8]
        if isinstance(x, dict) and x.get("name")
    ]
    custom_threats = [
        CustomThing.model_validate(x)
        for x in (data.get("custom_threats") or [])[:8]
        if isinstance(x, dict) and x.get("name")
    ]

    return GeneratedWorld(
        world_id=resolved_id,
        name=name,
        genre=genre,
        tagline=str(data.get("tagline", ""))[:240],
        use_srd_catalog=bool(data.get("use_srd_catalog", False)),
        ruleset=ruleset,
        director_notes=notes,
        clocks=clocks,
        lore_entries=lore_entries,
        custom_equipment=custom_equipment,
        custom_threats=custom_threats,
    )
