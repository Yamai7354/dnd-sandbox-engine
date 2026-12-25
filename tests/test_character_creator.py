"""Focused tests for genre-agnostic Character Creation and KG projection."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.character_creator import PlayerCharacter, generate_character_from_concept
from core.ruleset import AttributeDef, RuleSet


class _StubRouter:
    def __init__(self, reply: str) -> None:
        self.reply = reply

    async def generate_text(self, *_args, **_kwargs) -> str:
        return self.reply


@pytest.mark.asyncio
async def test_generate_character_matches_custom_scifi_ruleset() -> None:
    rs = RuleSet(
        id="erebus",
        name="Erebus Zero-G",
        genre="hard sci-fi",
        attributes=[
            AttributeDef(key="PILOT", label="Piloting"),
            AttributeDef(key="TECH", label="Tech"),
        ],
    )
    payload = json.dumps(
        {
            "name": "Juno Vance",
            "race": "Belt-born Human",
            "character_class": "Salvage Pilot",
            "background": "Disgraced Dockrunner",
            "hp": 18,
            "max_hp": 18,
            "ac": 13,
            "attributes": {"PILOT": 15, "TECH": 13},
            "skills": ["Zero-G EVA", "Hull Patching"],
            "equipment": ["Mag-Boots", "Plasma Torch"],
            "spells": [],
            "backstory": "Lost her last rig to an unpaid Helios debt.",
            "goal": "Clear her brother's name.",
            "flaw": "Never backs down from a dare.",
        }
    )
    char = await generate_character_from_concept(
        _StubRouter(payload),
        concept="burned-out orbital salvage pilot",
        ruleset=rs,
    )
    assert char.name == "Juno Vance"
    assert char.attributes == {"PILOT": 15, "TECH": 13}
    assert char.dead is False
    assert "Clear her brother's name." in char.to_prompt_summary()

    edges = char.to_kg_edges(world_id="erebus")
    assert all(e.namespace == "dnd:world:erebus" for e in edges)
    assert any(e.object_label == "Juno Vance" for e in edges)
    assert any(e.object_label == "Plasma Torch" for e in edges)


def test_player_character_validation_defaults() -> None:
    c = PlayerCharacter(name="Kael", character_class="Rogue")
    assert c.max_hp == 20
    assert c.hp == 20
    assert c.dead is False
