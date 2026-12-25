"""Focused tests for the genre-agnostic World Generator and Decision-gated rule flexibility."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.dm_pipeline_v2 import DMPipelineV2
from core.world_generator import generate_full_world


class _StubRouter:
    def __init__(self, reply: str) -> None:
        self.reply = reply

    async def generate_text(self, *_args, **_kwargs) -> str:
        return self.reply


class _StubDecision:
    async def decide(self, prompt: str, *, kind: str = "choice", options=None):
        if "strictly enforcing a mechanical rule" in prompt:
            return {"answer": False}
        if "uncertain risk" in prompt:
            return {"answer": True}
        if options:
            return {"choice": options[0]}
        return {"answer": True}


@pytest.mark.asyncio
async def test_world_generator_builds_space_campaign_from_scratch() -> None:
    payload = json.dumps(
        {
            "name": "Station Erebus-9",
            "genre": "hard sci-fi mystery",
            "tagline": "The reactor sings in a dead language.",
            "use_srd_catalog": False,
            "ruleset": {
                "name": "Erebus Zero-G",
                "core_roll": "2d6",
                "combat_style": "clock",
                "failure_mode": "fail_forward",
                "stakes": "scars",
                "attributes": [
                    {"key": "PILOT", "label": "Piloting", "description": "EVA & thrusters"},
                    {"key": "TECH", "label": "Tech", "description": "Airlocks, sensors, hacking"},
                ],
                "meters": [{"key": "O2", "label": "Oxygen", "max_value": 100, "default_value": 100}],
                "voice": {"prose_style": "clipped, claustrophobic, tactile"},
            },
            "premise": "A drifting research rig lost contact 48 hours ago.",
            "current_arc": "Find who vent-purged Deck C.",
            "starting_location": "Airlock Bay 4",
            "locations": [{"name": "Airlock Bay 4", "kind": "hub", "description": "Frost-lined bay."}],
            "factions": [{"name": "Helios Corp", "goal": "Recover the core", "secret": "Blame the crew"}],
            "npcs": [{"name": "Dr. Sato", "role": "Chief Engineer", "location": "Airlock Bay 4", "motive": "Survive"}],
            "quests": [{"title": "Ghost Signal", "kind": "story", "summary": "Trace the beacon."}],
            "clocks": [{"label": "Reactor Breach", "segments": 4, "kind": "threat", "consequence": "Hull loss"}],
            "lore": [
                {"title": "Cold Vacuum Rule", "content": "Sound dies outside the hull.", "category": "rule", "pinned": True}
            ],
            "custom_equipment": [{"name": "Plasma Torch", "kind": "tool", "description": "Cuts steel", "stats": "2d6"}],
            "custom_threats": [{"name": "Scrap Drone", "kind": "drone", "description": "Malfunctioning welder", "stats": "Armor 12"}],
        }
    )

    world = await generate_full_world(_StubRouter(payload), concept="space station mystery")
    assert world.world_id == "station-erebus-9"
    assert world.use_srd_catalog is False
    assert world.ruleset.core_roll == "2d6"
    assert [a.key for a in world.ruleset.attributes] == ["PILOT", "TECH"]
    assert [m.key for m in world.ruleset.meters] == ["O2"]
    assert len(world.lore_entries) == 1
    assert world.lore_entries[0].pinned is True
    assert len(world.clocks) == 1
    edges = world.to_kg_edges()
    assert all(e.namespace == "dnd:world:station-erebus-9" for e in edges)
    assert any(e.object_label == "Plasma Torch" for e in edges)
    assert any(e.object_label == "Scrap Drone" for e in edges)


@pytest.mark.asyncio
async def test_decision_gate_flags_when_rules_do_not_fit() -> None:
    pipeline = DMPipelineV2(llm_router=_StubRouter(""), decision_client=_StubDecision())
    assessment = await pipeline.assess_turn("I sit by the viewport and think about home.", genre="hard sci-fi")
    assert assessment["rules_fit"] is False
