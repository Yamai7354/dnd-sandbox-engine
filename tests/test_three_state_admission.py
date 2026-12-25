"""Focused tests for WAL mode, staged admission gate, and three-state memory contracts."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.memory.hub import CampaignMemoryHub, load_networkx_graph
from core.memory.three_state import (
    MemoryChannel,
    build_three_state_episode,
    evaluate_turn_admission,
)


def test_wal_mode_enabled_and_record_episode_persists(tmp_path: Path) -> None:
    hub = CampaignMemoryHub("wal_test", data_root=tmp_path, qdrant_url="")
    try:
        conn = sqlite3.connect(str(hub.kgk_db_path))
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        conn.close()
        assert mode.lower() == "wal"

        scope = hub.issue_campaign("default")
        ep = build_three_state_episode(
            player_id="p1",
            player_input="I smash open the vault door.",
            dm_reply="The iron hinges snap with a deafening echo.",
            intent="combat",
            location="Crypt",
            scene_mood="tense",
            roll_summary="d20(17)+3=20 vs DC 15 SUCCESS",
            reason="dice_outcome",
        )
        assert scope.record_episode(ep) is True

        graph = load_networkx_graph(hub.graph_path)
        assert graph.number_of_edges() == 3
        edge_channels = {d.get("properties", {}).get("channel") for _, _, d in graph.edges(data=True)}
        assert edge_channels == {"content", "experience", "perspective"}
    finally:
        hub.close()


def test_perspective_revision_preserves_history() -> None:
    ep = build_three_state_episode(
        player_id="p1",
        player_input="I watch the captain hide the letter.",
        dm_reply="She slips the sealed parchment into her boot.",
        intent="investigate",
    )
    old_persp = [r for r in ep.channels if r.channel == MemoryChannel.PERSPECTIVE][0]
    assert old_persp.is_current is True

    new_persp = ep.add_perspective_revision(
        new_text="She hid the letter to protect the witness, not to betray us."
    )
    assert old_persp.is_current is False
    assert new_persp.is_current is True
    assert new_persp.supersedes_id == old_persp.record_id
    assert new_persp.episode_id == ep.episode_id


@pytest.mark.asyncio
async def test_staged_admission_skips_chatter_and_promotes_consequences() -> None:
    chatter = await evaluate_turn_admission(
        player_id="p1",
        player_input="I sip my ale and nod.",
        dm_reply="The tavern hums quietly around you.",
        intent="roleplay",
        decision_client=None,
    )
    assert chatter.promote is False
    assert chatter.reason == "ephemeral_chatter"

    combat = await evaluate_turn_admission(
        player_id="p1",
        player_input="I lunge at the cultist.",
        dm_reply="Your blade grazes his cloak.",
        intent="combat",
        decision_client=None,
    )
    assert combat.promote is True
    assert combat.episode is not None
    assert len(combat.episode.channels) == 3

    rolled = await evaluate_turn_admission(
        player_id="p1",
        player_input="I bluff the guard.",
        dm_reply="He narrows his eyes, then steps aside.",
        intent="roleplay",
        roll_summary="d20(16)+2=18 vs DC 14 SUCCESS",
        decision_client=None,
    )
    assert rolled.promote is True
    assert rolled.reason == "dice_outcome"
