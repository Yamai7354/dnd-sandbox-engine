"""Dedicated relational SQLite catalog database (``<DND_DATA_DIR>/catalog.db``).

Keeps static reference templates (monsters, weapons, armor, items, spells, skills,
classes, races, feats, backgrounds, archetypes) out of the live narrative KG so:
- Queries filter deterministically by ``category`` and ``genre`` (zero cross-genre leakage).
- Worlds pull templates into ``dnd:world:<world_id>`` only when actually used/materialized.
- ``dnd_state.db``, ``kgk.db``, and ``diagnostics.db`` remain lean and isolated.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from collections import Counter
from pathlib import Path
from typing import Any

_CATALOG_CATEGORIES = {
    "Monster": "monsters",
    "Item": "items",
    "Weapon": "weapons",
    "Armor": "armor",
    "Magic": "magic",
    "Skill": "skills",
    "Condition": "conditions",
    "Class": "classes",
    "Race": "races",
    "Feat": "feats",
    "Background": "backgrounds",
    "Archetype": "archetypes",
    "Equipment": "equipment",
}


def resolve_catalog_db_path() -> Path:
    override = (os.getenv("DND_CATALOG_DB") or "").strip()
    if override:
        return Path(override)
    from .database import resolve_data_dir

    return resolve_data_dir() / "catalog.db"


class CatalogDB:
    """Thread-safe SQLite lookup store for reusable RPG reference templates."""

    def __init__(self, db_path: Path | None = None) -> None:
        self._db_path = db_path
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        path = self._db_path if self._db_path is not None else resolve_catalog_db_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=3.0)
        conn.row_factory = sqlite3.Row
        if not self._initialized:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS catalog_entries (
                    catalog_id TEXT PRIMARY KEY,
                    node_type TEXT NOT NULL,
                    category TEXT NOT NULL,
                    label TEXT NOT NULL,
                    source_document TEXT NOT NULL DEFAULT 'srd',
                    genre TEXT NOT NULL DEFAULT 'fantasy',
                    properties_json TEXT NOT NULL DEFAULT '{}',
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_catalog_cat_genre ON catalog_entries(category, genre)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_catalog_label ON catalog_entries(label)"
            )
            conn.commit()
            self._initialized = True
        return conn

    def upsert_entries(self, entries: list[dict[str, Any]]) -> int:
        if not entries:
            return 0
        now = time.time()
        rows = []
        for e in entries:
            cid = str(e.get("catalog_id") or e.get("id") or "").strip()
            if not cid:
                continue
            ntype = str(e.get("node_type") or e.get("type") or "Item")
            cat = str(e.get("category") or _CATALOG_CATEGORIES.get(ntype, "items"))
            label = str(e.get("label") or cid)
            src = str(e.get("source_document") or "srd")
            genre = str(e.get("genre") or "fantasy").lower()
            props = e.get("properties") if isinstance(e.get("properties"), dict) else {}
            rows.append((cid, ntype, cat, label, src, genre, json.dumps(props), now))
        conn = self._connect()
        try:
            conn.executemany(
                """
                INSERT OR REPLACE INTO catalog_entries (
                    catalog_id, node_type, category, label,
                    source_document, genre, properties_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
            return len(rows)
        finally:
            conn.close()

    def get(self, catalog_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM catalog_entries WHERE catalog_id = ?",
                (catalog_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "catalog_id": row["catalog_id"],
                "node_type": row["node_type"],
                "category": row["category"],
                "label": row["label"],
                "source_document": row["source_document"],
                "genre": row["genre"],
                "properties": json.loads(row["properties_json"] or "{}"),
            }
        finally:
            conn.close()

    def search(
        self,
        *,
        category: str | None = None,
        genre: str | None = None,
        query: str = "",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if category:
            clauses.append("category = ?")
            params.append(category.strip().lower())
        if genre:
            clauses.append("genre = ?")
            params.append(genre.strip().lower())
        if query.strip():
            clauses.append("LOWER(label) LIKE ?")
            params.append(f"%{query.strip().lower()}%")
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(max(1, min(limit, 500)))
        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM catalog_entries{where} ORDER BY label ASC LIMIT ?",
                params,
            ).fetchall()
            return [
                {
                    "catalog_id": r["catalog_id"],
                    "node_type": r["node_type"],
                    "category": r["category"],
                    "label": r["label"],
                    "source_document": r["source_document"],
                    "genre": r["genre"],
                    "properties": json.loads(r["properties_json"] or "{}"),
                }
                for r in rows
            ]
        finally:
            conn.close()

    def stats(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            total = int(conn.execute("SELECT COUNT(*) FROM catalog_entries").fetchone()[0])
            by_cat = {
                r["category"]: int(r["cnt"])
                for r in conn.execute(
                    "SELECT category, COUNT(*) AS cnt FROM catalog_entries GROUP BY category ORDER BY cnt DESC"
                ).fetchall()
            }
            by_genre = {
                r["genre"]: int(r["cnt"])
                for r in conn.execute(
                    "SELECT genre, COUNT(*) AS cnt FROM catalog_entries GROUP BY genre ORDER BY cnt DESC"
                ).fetchall()
            }
            return {"total": total, "by_category": by_cat, "by_genre": by_genre}
        finally:
            conn.close()

    def import_from_graph_json(self, graph_path: Path, *, default_genre: str = "fantasy") -> int:
        """Non-destructively copy ``dnd:catalog`` nodes from an existing ``graph.json`` into ``catalog.db``."""
        if not graph_path.exists():
            return 0
        data = json.loads(graph_path.read_text(encoding="utf-8"))
        entries: list[dict[str, Any]] = []
        for node in data.get("nodes", []):
            if str(node.get("namespace") or "") != "dnd:catalog":
                continue
            ntype = str(node.get("type") or "")
            if ntype in ("Hub", "Category", ""):
                continue
            props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
            entries.append(
                {
                    "catalog_id": str(node.get("id") or ""),
                    "node_type": ntype,
                    "category": _CATALOG_CATEGORIES.get(ntype, "items"),
                    "label": str(node.get("label") or node.get("id") or ""),
                    "source_document": str(props.get("source_document") or "srd"),
                    "genre": str(props.get("genre") or default_genre).lower(),
                    "properties": props,
                }
            )
        return self.upsert_entries(entries)

    def pull_into_kg(
        self,
        catalog_id: str,
        *,
        kernel: Any,
        world_ns: str,
        world_label: str = "World",
        actor: str = "catalog-pull",
    ) -> dict[str, Any] | None:
        """Materialize one template from ``catalog.db`` into a specific world's KG namespace."""
        if not world_ns.startswith("dnd:"):
            raise ValueError(f"Refusing non-dnd namespace '{world_ns}'.")
        rec = self.get(catalog_id)
        if rec is None:
            return None
        from models.entity import EntityCreate
        from models.relation import RelationCreate
        from models.statement import StatementCreate
        from namespaces import Namespace
        from provenance.models import ProvenanceRecord

        if kernel.namespaces.get(world_ns) is None:
            kernel.register_namespace(Namespace(id=world_ns, parent_id=None, description=f"World {world_label}"), actor=actor)
        scope = kernel.scope(world_ns, actor=actor)
        rel_map = {
            "monsters": "hosts_species",
            "weapons": "uses_weapon",
            "armor": "uses_armor",
            "items": "stocks_item",
            "magic": "enables_spell",
            "skills": "defines_skill",
            "classes": "allows_class",
            "races": "inhabited_by_species",
        }
        rel = rel_map.get(rec["category"], "uses_template")
        scope.ingest(
            StatementCreate(
                subject=EntityCreate(label=world_label, type="World", namespace=world_ns),
                relation=RelationCreate(label=rel, namespace=world_ns),
                object=EntityCreate(label=rec["label"], type=rec["node_type"], namespace=world_ns),
                provenance=ProvenanceRecord(
                    source="catalog_db",
                    source_id=rec["catalog_id"],
                    confidence=1.0,
                    metadata={"genre": rec["genre"], "category": rec["category"]},
                ),
                namespace=world_ns,
                properties={"catalog_id": rec["catalog_id"], **rec["properties"]},
            )
        )
        return rec
