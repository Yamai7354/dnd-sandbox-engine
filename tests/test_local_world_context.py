"""Focused tests for locality-aware KG context recall and lean DM scratchpad."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.memory.hub import CampaignMemoryHub
from core.story_director import (
    DirectorNotes,
    StoryFaction,
    StoryLocation,
    StoryNPC,
    StoryQuest,
    director_notes_to_edges,
    format_scratchpad_for_prompt,
)


def test_recall_local_world_context_filters_off_screen_npcs(tmp_path: Path) -> None:
    hub = CampaignMemoryHub("local_ctx", data_root=tmp_path, qdrant_url="")
    try:
        scope = hub.issue_campaign("ashvale")
        notes = DirectorNotes(
            premise="Shadow bleeds beneath Thornwake.",
            current_arc="Stop the barrow seal from cracking.",
            starting_location="Thornwake",
            locations=[
                StoryLocation(name="Thornwake", description="Foggy village", secret="Capped shaft", connected_to=["Old Watchtower"]),
                StoryLocation(name="Far Harbor", description="Distant port", secret="Smuggler vault"),
            ],
            npcs=[
                StoryNPC(name="Elara", role="Keeper", location="Thornwake", motive="Guard the lamp"),
                StoryNPC(name="Captain Briggs", role="Smuggler", location="Far Harbor", motive="Profit"),
            ],
            factions=[StoryFaction(name="Gloam Cult", goal="Break the seal", secret="Mayor leads it")],
            quests=[StoryQuest(title="Hold the Gate", kind="story", summary="Keep the barrow shut")],
            active_threads=["Lantern fuel running low"],
        )
        hub.ingest_contract_edges(director_notes_to_edges(notes, world_id="ashvale"))

        local = scope.recall_local_world_context("Thornwake", "I check the village well.")
        assert any("Thornwake" in line for line in local["location_lines"])
        assert any("Elara" in line for line in local["npc_lines"])
        assert not any("Captain Briggs" in line for line in local["npc_lines"])
        assert len(local["faction_lines"]) == 1
        assert len(local["quest_lines"]) == 1

        # Explicitly mentioning Far Harbor brings Captain Briggs into view!
        mentioned = scope.recall_local_world_context("Thornwake", "Did anyone hear from Far Harbor?")
        assert any("Captain Briggs" in line for line in mentioned["npc_lines"])

        prompt = format_scratchpad_for_prompt(notes, local)
        assert "PRIVATE DM SCRATCHPAD" in prompt
        assert "Elara" in prompt
        assert "Captain Briggs" not in prompt
        assert "Lantern fuel running low" in prompt
    finally:
        hub.close()
