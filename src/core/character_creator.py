"""Genre-agnostic Character Creator for the D&D Sandbox v2 engine.

Supports three creation paths:
1. Direct manual save (``PlayerCharacter`` validated against active ``RuleSet``)
2. Archetype lookup from seeded ``dnd:catalog`` ``Archetype`` nodes
3. AI concept generation via ``HELPER_MODEL`` matching any genre/ruleset
   (classic 5e fantasy *or* sci-fi / noir / horror / cozy)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .llm_client import ModelRouter
from .memory.contracts import KGEdgeContract, NodeType, RelationType, world_namespace
from .memory.hub import load_networkx_graph
from .ruleset import RuleSet


def _slug(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", (raw or "hero").strip()).strip("-").lower()
    return cleaned or "hero"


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


class PlayerCharacter(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    race: str = ""
    character_class: str = ""
    background: str = ""
    alignment: str = ""
    level: int = Field(default=1, ge=1, le=20)
    hp: int = Field(default=20, ge=0)
    max_hp: int = Field(default=20, ge=1)
    ac: int = Field(default=12, ge=1, le=30)
    dead: bool = False
    attributes: dict[str, int] = Field(default_factory=dict)
    skills: list[str] = Field(default_factory=list)
    equipment: list[str] = Field(default_factory=list)
    spells: list[str] = Field(default_factory=list)
    backstory: str = ""
    goal: str = ""
    flaw: str = ""

    def to_prompt_summary(self) -> str:
        """Compact character brief for Session Zero / Story Director grounding."""
        parts = [
            f"{self.name} — Lv {self.level} {self.race} {self.character_class}".strip(),
            f"HP {self.hp}/{self.max_hp}, AC {self.ac}",
        ]
        if self.background:
            parts.append(f"Background: {self.background}")
        if self.goal:
            parts.append(f"Goal: {self.goal}")
        if self.flaw:
            parts.append(f"Flaw: {self.flaw}")
        if self.backstory:
            parts.append(f"Backstory: {self.backstory[:260]}")
        if self.equipment:
            parts.append("Gear: " + ", ".join(self.equipment[:8]))
        return " | ".join(parts)

    def to_kg_edges(self, *, world_id: str = "default") -> list[KGEdgeContract]:
        """Project the player character + gear/skills/magic into ``dnd:world:<id>``."""
        w_ns = world_namespace(world_id)
        char_key = f"character:{_slug(self.name)}"
        edges: list[KGEdgeContract] = [
            KGEdgeContract(
                subject_key=f"cat:{world_id}:characters",
                subject_label="Characters",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CHARACTER,
                object_key=char_key,
                object_label=self.name[:160],
                object_type=NodeType.CHARACTER,
                namespace=w_ns,
                source_document="character_creator",
                properties=self.model_dump(),
            )
        ]
        for item in self.equipment[:8]:
            edges.append(
                KGEdgeContract(
                    subject_key=char_key,
                    subject_label=self.name[:160],
                    subject_type=NodeType.CHARACTER,
                    relation=RelationType.EQUIPPED_WITH,
                    object_key=f"item:{_slug(item)}",
                    object_label=item[:160],
                    object_type=NodeType.ITEM,
                    namespace=w_ns,
                    source_document="character_creator",
                )
            )
        for sk in self.skills[:6]:
            edges.append(
                KGEdgeContract(
                    subject_key=char_key,
                    subject_label=self.name[:160],
                    subject_type=NodeType.CHARACTER,
                    relation=RelationType.KNOWS_SKILL,
                    object_key=f"skill:{_slug(sk)}",
                    object_label=sk[:160],
                    object_type=NodeType.SKILL,
                    namespace=w_ns,
                    source_document="character_creator",
                )
            )
        for sp in self.spells[:6]:
            edges.append(
                KGEdgeContract(
                    subject_key=char_key,
                    subject_label=self.name[:160],
                    subject_type=NodeType.CHARACTER,
                    relation=RelationType.KNOWS_MAGIC,
                    object_key=f"spell:{_slug(sp)}",
                    object_label=sp[:160],
                    object_type=NodeType.MAGIC,
                    namespace=w_ns,
                    source_document="character_creator",
                )
            )
        return edges


def load_catalog_archetypes(
    graph_path: Path,
    *,
    limit: int = 25,
    catalog_db: Any | None = None,
) -> list[dict[str, Any]]:
    """Read seeded ``Archetype`` entries from SQL ``CatalogDB`` (falling back to ``graph.json``)."""
    try:
        from .catalog_db import CatalogDB

        cdb = catalog_db if catalog_db is not None else CatalogDB()
        rows = cdb.search(category="archetypes", limit=limit)
        if rows:
            return [{"label": r["label"], "id": r["catalog_id"]} for r in rows]
    except Exception:
        pass
    if not graph_path.exists():
        return []
    g = load_networkx_graph(graph_path)
    out: list[dict[str, Any]] = []
    for _nid, attrs in g.nodes(data=True):
        if attrs.get("type") != "Archetype":
            continue
        out.append({"label": attrs.get("label", "Archetype"), "id": _nid})
        if len(out) >= limit:
            break
    return out


async def generate_character_from_concept(
    llm_router: ModelRouter,
    *,
    concept: str,
    ruleset: RuleSet,
    name_hint: str = "",
) -> PlayerCharacter:
    """Create a complete, genre-authentic character grounded in the active ``RuleSet``."""
    attr_keys = [a.key for a in ruleset.attributes]
    attr_desc = ", ".join(f"{a.key} ({a.label})" for a in ruleset.attributes)
    prompt = (
        "Build a compelling, playable Level 1 RPG character matching the active ruleset and genre. "
        "Give them a concrete flaw and a burning personal goal so the DM can hook them immediately.\n\n"
        f"Genre: {ruleset.genre}\n"
        f"Ruleset: {ruleset.name} ({ruleset.core_roll})\n"
        f"Attributes to score (range 8–16): {attr_desc}\n"
        f"Concept: {concept}\n"
        + (f"Preferred Name: {name_hint}\n" if name_hint else "")
        + "\nReturn ONLY valid JSON with this exact shape:\n"
        "{\n"
        '  "name": "",\n'
        '  "race": "species/origin",\n'
        '  "character_class": "class/role",\n'
        '  "background": "",\n'
        '  "alignment": "",\n'
        '  "hp": 20,\n'
        '  "max_hp": 20,\n'
        '  "ac": 12,\n'
        f'  "attributes": {{{", ".join(f"\"{k}\": 10" for k in attr_keys)}}},\n'
        '  "skills": ["", ""],\n'
        '  "equipment": ["", "", ""],\n'
        '  "spells": [],\n'
        '  "backstory": "2 short vivid sentences",\n'
        '  "goal": "1 crisp sentence",\n'
        '  "flaw": "1 crisp sentence that causes trouble"\n'
        "}"
    )
    raw = await llm_router.generate_text(
        prompt,
        task_type="helper",
        system_prompt="You are a tabletop RPG character designer. Output strict JSON only.",
    )
    data = _parse_json_object(raw)
    max_hp = max(8, min(60, int(data.get("max_hp") or data.get("hp") or 20)))
    raw_attrs = data.get("attributes") if isinstance(data.get("attributes"), dict) else {}
    attrs = {k: max(1, min(20, int(raw_attrs.get(k, 10)))) for k in attr_keys}
    return PlayerCharacter(
        name=str(data.get("name") or name_hint or "Wanderer")[:80],
        race=str(data.get("race") or "")[:60],
        character_class=str(data.get("character_class") or "")[:60],
        background=str(data.get("background") or "")[:80],
        alignment=str(data.get("alignment") or "")[:40],
        level=1,
        hp=max_hp,
        max_hp=max_hp,
        ac=max(8, min(22, int(data.get("ac") or 12))),
        dead=False,
        attributes=attrs,
        skills=[str(x).strip() for x in (data.get("skills") or []) if str(x).strip()][:8],
        equipment=[str(x).strip() for x in (data.get("equipment") or []) if str(x).strip()][:10],
        spells=[str(x).strip() for x in (data.get("spells") or []) if str(x).strip()][:8],
        backstory=str(data.get("backstory") or "")[:500],
        goal=str(data.get("goal") or "")[:240],
        flaw=str(data.get("flaw") or "")[:240],
    )
