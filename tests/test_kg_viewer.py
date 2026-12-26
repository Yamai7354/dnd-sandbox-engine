"""Focused test for the PyVis Knowledge Graph viewer."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.memory.hub import CampaignMemoryHub
from core.memory.kg_viewer import get_kg_stats, render_kg_pyvis_html
from core.story_director import DirectorNotes, StoryFaction, StoryLocation, StoryNPC, director_notes_to_edges


def test_pyvis_kg_viewer_renders_stats_and_html(tmp_path: Path) -> None:
    hub = CampaignMemoryHub("kg_view_test", data_root=tmp_path, qdrant_url="")
    try:
        hub.issue_campaign("ashvale")
        notes = DirectorNotes(
            starting_location="Thornwake",
            locations=[StoryLocation(name="Thornwake", description="Foggy village")],
            factions=[StoryFaction(name="Gloam Cult", goal="Break seal")],
            npcs=[StoryNPC(name="Elara", role="Keeper", location="Thornwake")],
        )
        hub.ingest_contract_edges(
            director_notes_to_edges(notes, world_id="ashvale"),
            export_namespaces=["dnd:world:ashvale"],
        )

        stats = get_kg_stats(hub.graph_path)
        assert stats["nodes"] >= 3
        assert stats["edges"] >= 3

        html_doc = render_kg_pyvis_html(hub.graph_path, scope="world", limit=100)
        assert "D&amp;D Knowledge Graph" in html_doc
        assert "Thornwake" in html_doc
        assert "Elara" in html_doc

        overview_doc = render_kg_pyvis_html(hub.graph_path, scope="overview")
        assert "dnd hub" in overview_doc
        assert "Shared Catalog" in overview_doc
        assert "World: default" in overview_doc
    finally:
        hub.close()
