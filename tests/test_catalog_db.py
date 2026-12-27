"""Isolated tests for SQLite catalog.db and pull-on-use KG materialization."""

from __future__ import annotations

import json
from pathlib import Path

from kgk import KnowledgeGraphKernel

from core.catalog_db import CatalogDB


def test_catalog_db_genre_filtering_prevents_leakage(tmp_path: Path):
    cat = CatalogDB(db_path=tmp_path / "catalog.db")
    inserted = cat.upsert_entries([
        {"catalog_id": "mon:goblin", "node_type": "Monster", "label": "Goblin", "genre": "fantasy", "properties": {"cr": "1/4"}},
        {"catalog_id": "mon:drone", "node_type": "Monster", "label": "Security Drone", "genre": "scifi", "properties": {"cr": "1"}},
        {"catalog_id": "wpn:laser", "node_type": "Weapon", "label": "Laser Pistol", "genre": "scifi"},
    ])
    assert inserted == 3

    scifi_monsters = cat.search(category="monsters", genre="scifi")
    assert [m["label"] for m in scifi_monsters] == ["Security Drone"]
    fantasy_monsters = cat.search(category="monsters", genre="fantasy")
    assert [m["label"] for m in fantasy_monsters] == ["Goblin"]
    assert cat.stats()["total"] == 3


def test_pull_into_kg_only_materializes_requested_template(tmp_path: Path):
    cat = CatalogDB(db_path=tmp_path / "catalog.db")
    cat.upsert_entries([
        {"catalog_id": "mon:goblin", "node_type": "Monster", "label": "Goblin", "genre": "fantasy"},
        {"catalog_id": "mon:drone", "node_type": "Monster", "label": "Security Drone", "genre": "scifi"},
    ])
    kernel = KnowledgeGraphKernel()
    pulled = cat.pull_into_kg(
        "mon:drone",
        kernel=kernel,
        world_ns="dnd:world:orbital-station",
        world_label="Orbital Station",
    )
    assert pulled is not None and pulled["label"] == "Security Drone"
    labels = {e.label for e in kernel.store.all_entities()}
    assert "Security Drone" in labels
    assert "Goblin" not in labels  # Never pulled into scifi world!


def test_import_from_graph_json_copies_only_catalog_nodes(tmp_path: Path):
    gp = tmp_path / "graph.json"
    gp.write_text(json.dumps({
        "nodes": [
            {"id": "mon:wolf", "label": "Wolf", "type": "Monster", "namespace": "dnd:catalog", "properties": {"cr": "1/4"}},
            {"id": "ep:1", "label": "Episode 1", "type": "Event", "namespace": "dnd:campaign:default"},
        ],
        "links": [],
    }), encoding="utf-8")

    cat = CatalogDB(db_path=tmp_path / "catalog.db")
    assert cat.import_from_graph_json(gp) == 1
    assert cat.get("mon:wolf")["label"] == "Wolf"
    assert cat.get("ep:1") is None
