"""Focused tests for Story Director genesis, hidden prompt formatting, and off-screen replanning."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.campaign_state import DynamicClock
from core.dm_context_pipeline import DM_PROVIDER_ORDER, build_dm_context_pipeline
from core.ruleset import get_preset_ruleset
from core.story_director import (
    DirectorNotes,
    StoryFaction,
    StoryNPC,
    StoryQuest,
    advance_director_plan,
    compact_old_episodes,
    director_notes_to_edges,
    format_director_notes_for_prompt,
    generate_world_blueprint,
    should_replan_director,
)


class _StubRouter:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[str] = []

    async def generate_text(self, prompt: str, **_kwargs) -> str:
        self.calls.append(prompt)
        return self.reply


def test_director_notes_to_edges_uses_world_namespace() -> None:
    notes = DirectorNotes(
        premise="Ash falls over the harbor.",
        current_arc="Stop the lantern cult.",
        factions=[StoryFaction(name="Lantern Cult", goal="Dim the beacon", secret="Led by the mayor")],
        npcs=[StoryNPC(name="Vex", role="Harbormaster", faction="Lantern Cult", motive="Survival", secret="Has the key")],
        quests=[StoryQuest(title="The Dying Beacon", kind="story", summary="Investigate the lighthouse")],
    )
    edges = director_notes_to_edges(notes, world_id="ashport")
    assert len(edges) == 4
    assert all(e.namespace == "dnd:world:ashport" for e in edges)
    assert any(e.subject_key == "cat:ashport:quests:story" for e in edges)

    prompt_text = format_director_notes_for_prompt(notes)
    assert "PRIVATE DM NOTES" in prompt_text
    assert "Led by the mayor" in prompt_text


def test_should_replan_director_gates_correctly() -> None:
    notes = DirectorNotes(turn_counter=1, last_planned_turn=0)
    assert should_replan_director(notes, intent="roleplay", interval=3) is False
    assert should_replan_director(notes, intent="travel", interval=3) is True
    assert should_replan_director(notes, intent="combat", interval=3) is True
    notes.turn_counter = 3
    assert should_replan_director(notes, intent="roleplay", interval=3) is True
    assert should_replan_director(None, intent="combat", interval=3) is False


@pytest.mark.asyncio
async def test_generate_blueprint_and_advance_plan() -> None:
    rs = get_preset_ruleset("dnd_5e_lite")
    blueprint_json = json.dumps(
        {
            "premise": "A drowned clocktower chimes every night.",
            "current_arc": "Find who is rewinding the tide.",
            "starting_location": "Saltmere",
            "locations": [{"name": "Saltmere", "kind": "hub", "description": "Foggy port."}],
            "factions": [{"name": "Tidewardens", "goal": "Seal the vault", "secret": "Cursed bloodline"}],
            "npcs": [{"name": "Maren", "role": "Innkeeper", "location": "Saltmere", "motive": "Protect brother"}],
            "quests": [{"title": "Below the Chime", "kind": "story", "summary": "Enter the tower."}],
            "active_threads": ["Chimes started early"],
            "foreshadowing": ["Rusty saltwater in the well"],
            "next_beats": ["Dockside ambush"],
            "secret_twists": ["Maren's brother rang the bell"],
            "clocks": [{"label": "Spring Tide Rises", "segments": 4, "kind": "threat", "consequence": "Harbor floods"}],
        }
    )
    stub = _StubRouter(blueprint_json)
    notes, clocks = await generate_world_blueprint(stub, ruleset=rs, world_idea="Foggy coastal mystery")
    assert notes.starting_location == "Saltmere"
    assert len(clocks) == 1
    assert clocks[0].segments == 4

    plan_json = json.dumps(
        {
            "active_threads": ["Cultists spotted at the pier"],
            "foreshadowing": ["A wet footprint leads upstairs"],
            "next_beats": ["Offer a desperate bargain"],
            "secret_twists": ["The clock counts backwards"],
            "tick_clock_ids": [clocks[0].id],
        }
    )
    notes.turn_counter = 3
    updated, tick_ids = await advance_director_plan(
        _StubRouter(plan_json),
        notes=notes,
        clocks=clocks,
        recent_history="user: I inspect the pier.",
        player_input="I follow the wet footprints.",
        dm_reply="The footprints vanish at the cellar door.",
        ruleset=rs,
    )
    assert updated.last_planned_turn == 3
    assert tick_ids == [clocks[0].id]
    assert "Cultists spotted at the pier" in updated.active_threads


@pytest.mark.asyncio
async def test_mar_context_pipeline_includes_director_notes() -> None:
    from agent_runtime.contracts import RunContext, RunRequest

    pipeline = build_dm_context_pipeline()
    req = RunRequest(
        run_id="r1",
        agent_id="dnd-dm",
        input="I listen at the door.",
        metadata={
            "director_notes": "PRIVATE DM NOTES\nMain Arc: Stop the cult.",
            "state_snapshot": "Active Player ID: p1",
        },
    )
    frags = await pipeline.assemble(DM_PROVIDER_ORDER, context=RunContext.from_request(req))
    contents = "\n".join(str(f.content) for f in frags)
    assert "Active Player ID" in contents
    assert "DIRECTOR'S NOTEBOOK (PRIVATE)" in contents
    assert "Stop the cult." in contents


@pytest.mark.asyncio
async def test_compact_old_episodes_preserves_recent_and_bounds_chapters() -> None:
    episodes = [
        {"episode_id": f"ep:{i}", "location": f"Room {i}", "content": f"Event {i}", "perspective": f"Meaning {i}"}
        for i in range(10)
    ]
    notes = DirectorNotes()
    notes, did_compact = await compact_old_episodes(
        _StubRouter("The party cleared Rooms 0 through 3 and uncovered the brass seal."),
        notes=notes,
        episodes=episodes,
        keep_recent=6,
        min_batch=4,
        max_chapters=2,
    )
    assert did_compact is True
    assert notes.compacted_episode_ids == ["ep:0", "ep:1", "ep:2", "ep:3"]
    assert len(notes.chapter_summaries) == 1
    assert "brass seal" in format_director_notes_for_prompt(notes)

    # Re-running with the same episodes must NOT double-compact
    notes, did_again = await compact_old_episodes(
        _StubRouter("Should not be called"),
        notes=notes,
        episodes=episodes,
        keep_recent=6,
        min_batch=4,
        max_chapters=2,
    )
    assert did_again is False

