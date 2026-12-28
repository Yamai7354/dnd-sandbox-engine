"""Isolated tests for P15 presentation/art integrity & P16 starter registry (DND-081–DND-090)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.core.database import Base
from src.core.starter_adventures import STARTERS, build_starter_blueprint, starter_by_id
from src.core.world_compiler import compile_blueprint_to_session


def _make_session(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'p16_state.db'}", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def test_p15_stoneglass_bundled_art_preserved() -> None:
    """DND-081: bundled Stoneglass JPG/PNG source artwork remains intact on disk."""
    art_dir = Path("docs/design/artwork/the-open-road")
    assert art_dir.exists()
    assert (art_dir / "stoneglass-harbor.png").exists()
    assert (art_dir / "the-open-road.png").exists()


def test_p16_starter_registry_isolation_and_gates(tmp_path: Path) -> None:
    """DND-087 & DND-088: open_road and dying_kingdom compile independently; incomplete starters remain gated."""
    assert starter_by_id("open_road")["available"] is True
    assert starter_by_id("dying_kingdom")["available"] is True
    preview_ids = [s["id"] for s in STARTERS if not s["available"]]
    assert set(preview_ids) == {"lurking_dark", "blood_and_iron", "courts_and_daggers", "long_wander"}

    for pid in preview_ids:
        with pytest.raises(ValueError, match="not currently playable"):
            build_starter_blueprint(pid, "req-1", f"world-{pid}")

    bp_sg = build_starter_blueprint("open_road", "req-sg-1", "world_sg")
    bp_dk = build_starter_blueprint("dying_kingdom", "req-dk-1", "world_dk")

    # Zero cross-world bleed in titles, locations, NPCs, creatures, or items
    assert bp_sg.name != bp_dk.name
    assert {l.name for l in bp_sg.locations}.isdisjoint({l.name for l in bp_dk.locations})
    assert {a.name for a in bp_sg.actors}.isdisjoint({a.name for a in bp_dk.actors})
    assert {c.name for c in bp_sg.creature_templates}.isdisjoint({c.name for c in bp_dk.creature_templates})

    db = _make_session(tmp_path)
    try:
        r1 = compile_blueprint_to_session(db, bp_sg, campaign_id="camp_p16", world_id="world_sg")
        r2 = compile_blueprint_to_session(db, bp_dk, campaign_id="camp_p16", world_id="world_dk")
        assert r1["revision"] >= 1 and r2["revision"] >= 1
        assert r1["world_id"] != r2["world_id"]
    finally:
        db.close()
