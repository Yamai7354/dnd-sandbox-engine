"""Focused tests for KG contracts, third-party source switch, and seed idempotency."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.memory.contracts import (
    CATALOG_NAMESPACE,
    HUB_NAMESPACE,
    KGNodeContract,
    NodeType,
    is_source_enabled,
    world_namespace,
)
from core.memory.hub import CampaignMemoryHub, load_networkx_graph
from scripts.seed_kg import collect_seed_edges


def test_contract_rejects_non_dnd_namespace() -> None:
    with pytest.raises(ValueError, match="dnd:"):
        KGNodeContract(
            key="monster:goblin",
            label="Goblin",
            node_type=NodeType.MONSTER,
            namespace="kgk_default",
        )


def test_third_party_switch_gates_open5e_sources(tmp_path: Path) -> None:
    assert is_source_enabled("srd-2014", include_third_party=False) is True
    assert is_source_enabled("a5e", include_third_party=False) is False
    assert is_source_enabled("a5e", include_third_party=True) is True

    srd_dir = tmp_path / "srd"
    srd_dir.mkdir(parents=True)
    (srd_dir / "open5e_feats.json").write_text(
        json.dumps(
            [
                {"name": "Grappler", "desc": "SRD feat", "document": {"key": "srd-2014"}},
                {"name": "Third Party Feat", "desc": "A5e feat", "document": {"key": "a5e"}},
            ]
        ),
        encoding="utf-8",
    )

    edges_core, _ = collect_seed_edges(datasets_dir=tmp_path, include_third_party=False)
    labels_core = {e.object_label for e in edges_core}
    assert "Grappler" in labels_core
    assert "Third Party Feat" not in labels_core

    edges_all, _ = collect_seed_edges(datasets_dir=tmp_path, include_third_party=True)
    labels_all = {e.object_label for e in edges_all}
    assert "Grappler" in labels_all
    assert "Third Party Feat" in labels_all


def test_seed_is_idempotent_and_exports_networkx(tmp_path: Path) -> None:
    datasets_dir = tmp_path / "datasets"
    datasets_dir.mkdir()
    (datasets_dir / "aidedd_blocks2.csv").write_text(
        "name,size,type,alignment,languages,ac,hp,cr,speed,swim,fly,senses,strength,dex,con,intel,wis,cha,attributes,actions,legendary_actions,source\n"
        "goblin,small,humanoid,neutral evil,Common,15,7,0.25,30,0,0,darkvision 60 ft,8,14,10,10,8,8,Nimble Escape,Scimitar,none,MM\n",
        encoding="utf-8",
    )
    (datasets_dir / "roll_20_items.csv").write_text(
        "item,type,notes,item_rarity,weight,attunement,details,modifiers,ac,save,stealth,damage,damage_type,duration,secondary damage,range,properties\n"
        "longsword,weapon,,common,3,0,A trusty blade,,,,,1d8,slashing,,,,versatile\n",
        encoding="utf-8",
    )
    (datasets_dir / "dndbeyond_equips.csv").write_text(
        "Name,Type1,Type2,Weight (lbs),Price (golds)\nLongsword,Weapon,Melee,3,15\n",
        encoding="utf-8",
    )

    edges, counts = collect_seed_edges(datasets_dir=datasets_dir, world_id="default")
    assert counts["monsters"] == 1
    assert counts["equipment"] == 1

    hub = CampaignMemoryHub("test_seed", data_root=tmp_path / "data", qdrant_url="")
    try:
        scope = hub.issue_campaign("default")
        ns_list = [HUB_NAMESPACE, CATALOG_NAMESPACE, world_namespace("default"), scope.campaign_ns]
        inserted_1, skipped_1 = hub.ingest_contract_edges(edges, export_namespaces=ns_list)
        assert inserted_1 == len(edges)
        assert skipped_1 == 0

        inserted_2, skipped_2 = hub.ingest_contract_edges(edges, export_namespaces=ns_list)
        assert inserted_2 == 0
        assert skipped_2 == len(edges)

        graph = load_networkx_graph(hub.graph_path)
        assert graph.number_of_nodes() > 0
        assert graph.number_of_edges() == len(edges)
    finally:
        hub.close()
