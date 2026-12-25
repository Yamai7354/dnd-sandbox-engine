import pytest

from src.core.ai_clients import openrouter_extra_body
from src.core.memory.hub import (
    CampaignMemoryHub,
    assert_safe_collection_name,
    export_networkx_graph,
    load_networkx_graph,
)
from src.core.speech import sanitize_tts_text, voice_settings_for_cues


@pytest.mark.parametrize("bad_name", ["", "kgk_mxbai_1024", "kgk_768", "ape_memory", "char:ruoxi", "world:x", "shared"])
def test_qdrant_collection_guard_rejects_crs_and_unprefixed_names(bad_name):
    with pytest.raises(ValueError):
        assert_safe_collection_name(bad_name)


def test_qdrant_collection_guard_accepts_dnd_prefix():
    assert assert_safe_collection_name("dnd_kgk_768") == "dnd_kgk_768"


def test_campaign_memory_hub_isolates_paths_and_namespaces(tmp_path):
    hub_a = CampaignMemoryHub("Shadow Vale", data_root=tmp_path, qdrant_url="", use_memory_only=True)
    hub_b = CampaignMemoryHub("Iron Coast", data_root=tmp_path, qdrant_url="", use_memory_only=True)
    scope_a = hub_a.issue_campaign("Eldoria")
    scope_b = hub_b.issue_campaign("Eldoria")

    assert hub_a.kgk_db_path != hub_b.kgk_db_path
    assert scope_a.graph_path != scope_b.graph_path
    assert scope_a.campaign_ns != scope_b.campaign_ns
    assert scope_a.campaign_ns.startswith("dnd:campaign:")
    assert scope_a.world_ns.startswith("dnd:world:")

    g = scope_a.build_networkx_graph()
    g.add_node("loc-1", label="Tavern")
    export_networkx_graph(g, scope_a.graph_path)
    loaded = load_networkx_graph(scope_a.graph_path)
    assert "loc-1" in loaded.nodes
    assert not scope_b.graph_path.exists()


def test_speech_sanitization_and_cue_settings():
    raw = "[cue: tense, urgent] *Lowers his voice.* Run for the gate!"
    assert sanitize_tts_text(raw) == "Run for the gate!"
    settings = voice_settings_for_cues(raw)
    assert settings["stability"] < 0.4
    assert settings["style"] > 0.4


def test_openrouter_extra_body_only_applies_to_openrouter():
    assert openrouter_extra_body("https://openrouter.ai/api/v1") == {"reasoning": {"enabled": False}}
    assert openrouter_extra_body("http://127.0.0.1:1234/v1") == {}


def test_campaign_scope_record_and_recall_turn(tmp_path):
    hub = CampaignMemoryHub("recall-test", data_root=tmp_path, qdrant_url="", use_memory_only=True)
    scope = hub.issue_campaign("testworld")
    scope.record_turn(
        player_id="player_1",
        player_input="I bribe the gate guard.",
        dm_reply="The guard pockets the silver and waves you into the rain.",
        intent="persuade",
        location="North Gate",
    )
    snippets = scope.recall_recent(limit=5)
    assert len(snippets) == 1
    assert "North Gate" in snippets[0]
    assert "bribe the gate guard" in snippets[0]
    assert scope.graph_path.exists()
