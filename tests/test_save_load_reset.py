"""Focused tests for Save/Load/Reset while keeping dnd:catalog intact."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.database import add_chat_message, init_db
from core.memory.contracts import CATALOG_NAMESPACE, KGEdgeContract, NodeType, RelationType
from core.memory.hub import CampaignMemoryHub
from core.story_director import DirectorNotes, StoryNPC, director_notes_to_edges


def test_reset_clears_campaign_and_world_but_preserves_catalog(tmp_path: Path) -> None:
    hub = CampaignMemoryHub("reset_test", data_root=tmp_path, qdrant_url="")
    try:
        scope = hub.issue_campaign("default")
        # Seed 1 catalog node + 1 world NPC
        hub.ingest_contract_edges(
            [
                KGEdgeContract(
                    subject_key="cat:catalog:monsters",
                    subject_label="Monsters",
                    subject_type=NodeType.CATEGORY,
                    relation=RelationType.HAS_CATEGORY,
                    object_key="monster:goblin",
                    object_label="Goblin",
                    object_type=NodeType.MONSTER,
                    namespace=CATALOG_NAMESPACE,
                ),
                *director_notes_to_edges(
                    DirectorNotes(npcs=[StoryNPC(name="Elara", role="Keeper")]),
                    world_id="default",
                ),
            ]
        )
        removed = hub.reset_campaign_and_world(world_id="default")
        assert removed["statements"] >= 1
        # Catalog node MUST still exist
        remaining = [
            e.label
            for e in hub._kernel.store.all_entities()
            if getattr(e, "namespace", None) == CATALOG_NAMESPACE
        ]
        assert "Goblin" in remaining
        # World NPC MUST be cleared
        local = scope.recall_local_world_context("Thornwake", "Elara")
        assert local["npc_lines"] == []
    finally:
        hub.close()
