"""Dedicated relational SQLite catalog database (``<DND_DATA_DIR>/catalog.db``).

Keeps static reference templates (monsters, weapons, armor, items, spells, skills,
classes, races, feats, backgrounds, archetypes, plus curated fantasy vocabulary:
materials, biomes, cultures, professions, settlements, behaviors, faction archetypes,
recipes, and magic traditions) out of the live narrative KG so:
- Queries filter deterministically by ``category``, ``node_type``, ``genre``, and ``tags``.
- Worlds pull pinned template snapshots into ``dnd:world:<world_id>`` only when used.
- Private/local entries are never automatically promoted to the shared catalog.
- ``dnd_state.db``, ``kgk.db``, and ``diagnostics.db`` remain lean and isolated.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

CATALOG_SCHEMA_VERSION = 2

_CATALOG_CATEGORIES: dict[str, str] = {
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
    # P11 curated original fantasy vocabulary (DND-064)
    "Material": "materials",
    "Biome": "biomes",
    "Culture": "cultures",
    "Profession": "professions",
    "Settlement": "settlements",
    "Behavior": "behaviors",
    "FactionArchetype": "faction_archetypes",
    "Recipe": "recipes",
    "MagicTradition": "magic_traditions",
}

# Per-type question applicability and requiredness metadata (DND-064 / DND-069).
QUESTION_TAXONOMY: dict[str, dict[str, Any]] = {
    "Biome": {
        "category": "biomes",
        "required_for_world": True,
        "applicable_questions": ["climate", "hazard_level", "dominant_resources", "fauna_types"],
        "prompt_hint": "What kind of terrain and weather define this region?",
    },
    "Settlement": {
        "category": "settlements",
        "required_for_world": True,
        "applicable_questions": ["size", "primary_trade", "governance", "security_level"],
        "prompt_hint": "What holds this community together and how is it ruled?",
    },
    "Culture": {
        "category": "cultures",
        "required_for_world": False,
        "applicable_questions": ["values", "taboos", "naming_style", "architecture"],
        "prompt_hint": "What customs or values distinguish the people here?",
    },
    "Profession": {
        "category": "professions",
        "required_for_world": False,
        "applicable_questions": ["role_in_economy", "tools", "guild_affiliation"],
        "prompt_hint": "What work shapes daily life in this settlement?",
    },
    "Material": {
        "category": "materials",
        "required_for_world": False,
        "applicable_questions": ["abundance", "source_biome", "crafting_uses", "rarity_tier"],
        "prompt_hint": "Which natural or worked materials are prized or scarce here?",
    },
    "Monster": {
        "category": "monsters",
        "required_for_world": False,
        "applicable_questions": ["habitat", "diet", "temperament", "cognition_kind", "population_bound"],
        "prompt_hint": "Where does this creature live and how does it react to intruders?",
    },
    "Behavior": {
        "category": "behaviors",
        "required_for_world": False,
        "applicable_questions": ["trigger", "preferred_response", "territoriality"],
        "prompt_hint": "How do local creatures behave when threatened or hungry?",
    },
    "FactionArchetype": {
        "category": "faction_archetypes",
        "required_for_world": True,
        "applicable_questions": ["goal", "methods", "resource_focus", "rival_pressure"],
        "prompt_hint": "What groups compete for influence or resources?",
    },
    "MagicTradition": {
        "category": "magic_traditions",
        "required_for_world": False,
        "applicable_questions": ["source_of_power", "social_standing", "cost_or_risk"],
        "prompt_hint": "How is magic practiced, limited, or viewed by ordinary folk?",
    },
    "Recipe": {
        "category": "recipes",
        "required_for_world": False,
        "applicable_questions": ["required_materials", "required_tool", "output_item"],
        "prompt_hint": "What can skilled artisans craft from local materials?",
    },
    "Weapon": {
        "category": "weapons",
        "required_for_world": False,
        "applicable_questions": ["material", "weight_class", "availability"],
        "prompt_hint": "What arms are common or restricted in this setting?",
    },
    "Armor": {
        "category": "armor",
        "required_for_world": False,
        "applicable_questions": ["material", "protection_tier", "availability"],
        "prompt_hint": "What armor suits the local climate and conflict level?",
    },
    "Item": {
        "category": "items",
        "required_for_world": False,
        "applicable_questions": ["utility", "rarity_tier", "source_material"],
        "prompt_hint": "What everyday or rare goods circulate in local markets?",
    },
    "Magic": {
        "category": "magic",
        "required_for_world": False,
        "applicable_questions": ["tradition", "rarity_tier", "allowed_in_setting"],
        "prompt_hint": "Which spells or rituals fit the world's magic level?",
    },
    "Class": {
        "category": "classes",
        "required_for_world": True,
        "applicable_questions": ["allowed_in_setting", "cultural_fit"],
        "prompt_hint": "Which adventurer paths make sense in this world?",
    },
    "Race": {
        "category": "races",
        "required_for_world": True,
        "applicable_questions": ["allowed_in_setting", "homeland", "population_share"],
        "prompt_hint": "Which peoples inhabit this world?",
    },
    "Skill": {"category": "skills", "required_for_world": False, "applicable_questions": ["emphasis"]},
    "Feat": {"category": "feats", "required_for_world": False, "applicable_questions": ["allowed_in_setting"]},
    "Condition": {"category": "conditions", "required_for_world": False, "applicable_questions": ["severity"]},
    "Background": {"category": "backgrounds", "required_for_world": False, "applicable_questions": ["social_origin"]},
    "Archetype": {"category": "archetypes", "required_for_world": False, "applicable_questions": ["role_fit"]},
}

# Curated original fantasy vocabulary entries (non-copyrighted, compact, world-agnostic).
CURATED_FANTASY_VOCABULARY: list[dict[str, Any]] = [
    # Materials
    {"catalog_id": "cat:material:salt_timber", "node_type": "Material", "label": "Salt-Cured Timber", "tags": ["coastal", "building", "common"], "properties": {"abundance": "normal", "crafting_uses": ["ships", "spears", "shelter"]}},
    {"catalog_id": "cat:material:bog_iron", "node_type": "Material", "label": "Bog Iron", "tags": ["marsh", "metal", "common"], "properties": {"abundance": "scarce", "crafting_uses": ["weapons", "tools", "hardware"]}},
    {"catalog_id": "cat:material:drift_glass", "node_type": "Material", "label": "Drift Glass", "tags": ["coastal", "crafted", "uncommon"], "properties": {"abundance": "scarce", "crafting_uses": ["lanterns", "lenses", "charms"]}},
    {"catalog_id": "cat:material:waxed_linen", "node_type": "Material", "label": "Waxed Linen", "tags": ["trade", "cloth", "common"], "properties": {"abundance": "normal", "crafting_uses": ["cloaks", "sails", "bandages"]}},
    {"catalog_id": "cat:material:chitin_plate", "node_type": "Material", "label": "Brine Chitin", "tags": ["coastal", "monster_drop", "uncommon"], "properties": {"abundance": "scarce", "crafting_uses": ["armor", "shields"]}},
    {"catalog_id": "cat:material:amber_resin", "node_type": "Material", "label": "Amber Resin", "tags": ["forest", "alchemy", "uncommon"], "properties": {"abundance": "normal", "crafting_uses": ["seals", "salves", "torches"]}},
    # Biomes
    {"catalog_id": "cat:biome:tidal_harbor", "node_type": "Biome", "label": "Tidal Harbor", "tags": ["coastal", "exploration", "heroic"], "properties": {"climate": "damp maritime", "hazard_level": "low"}},
    {"catalog_id": "cat:biome:fog_moor", "node_type": "Biome", "label": "Fogbound Moor", "tags": ["dark", "gothic", "wilderness"], "properties": {"climate": "cold misty", "hazard_level": "medium"}},
    {"catalog_id": "cat:biome:highland_pass", "node_type": "Biome", "label": "Highland Pass", "tags": ["war", "exploration", "mountain"], "properties": {"climate": "windswept alpine", "hazard_level": "medium"}},
    {"catalog_id": "cat:biome:border_wood", "node_type": "Biome", "label": "Border Timberland", "tags": ["heroic", "exploration", "forest"], "properties": {"climate": "temperate", "hazard_level": "low"}},
    {"catalog_id": "cat:biome:sunken_fen", "node_type": "Biome", "label": "Sunken Fen", "tags": ["dark", "marsh", "survival"], "properties": {"climate": "humid overcast", "hazard_level": "high"}},
    # Cultures
    {"catalog_id": "cat:culture:harbor_folk", "node_type": "Culture", "label": "Harbor Folk", "tags": ["coastal", "trade", "pragmatic"], "properties": {"values": ["reliability", "fair weight", "safe mooring"]}},
    {"catalog_id": "cat:culture:march_wardens", "node_type": "Culture", "label": "March Wardens", "tags": ["war", "border", "disciplined"], "properties": {"values": ["watchfulness", "oathkeeping", "grit"]}},
    {"catalog_id": "cat:culture:guild_burghers", "node_type": "Culture", "label": "Guild Burghers", "tags": ["intrigue", "urban", "mercantile"], "properties": {"values": ["contracts", "reputation", "leverage"]}},
    {"catalog_id": "cat:culture:hearth_kin", "node_type": "Culture", "label": "Hearth Kin", "tags": ["heroic", "rural", "hospitable"], "properties": {"values": ["hospitality", "kinship", "craft"]}},
    # Professions
    {"catalog_id": "cat:prof:dock_factor", "node_type": "Profession", "label": "Dock Factor", "tags": ["coastal", "trade"], "properties": {"role_in_economy": "shipping and manifests"}},
    {"catalog_id": "cat:prof:smith", "node_type": "Profession", "label": "Ironwright", "tags": ["craft", "war", "settlement"], "properties": {"role_in_economy": "tools, weapons, repairs"}},
    {"catalog_id": "cat:prof:apothecarist", "node_type": "Profession", "label": "Salve-Maker", "tags": ["healing", "alchemy", "settlement"], "properties": {"role_in_economy": "remedies and tonics"}},
    {"catalog_id": "cat:prof:watch_captain", "node_type": "Profession", "label": "Watch Captain", "tags": ["order", "war", "intrigue"], "properties": {"role_in_economy": "security and patrols"}},
    {"catalog_id": "cat:prof:wayfarer", "node_type": "Profession", "label": "Road Guide", "tags": ["exploration", "travel"], "properties": {"role_in_economy": "scouting and safe passage"}},
    # Settlements
    {"catalog_id": "cat:settlement:market_port", "node_type": "Settlement", "label": "Market Port", "tags": ["coastal", "trade", "intrigue"], "properties": {"size": "town", "governance": "guild council"}},
    {"catalog_id": "cat:settlement:watch_hamlet", "node_type": "Settlement", "label": "Watch Hamlet", "tags": ["border", "heroic", "exploration"], "properties": {"size": "village", "governance": "elected reeve"}},
    {"catalog_id": "cat:settlement:garrison_keep", "node_type": "Settlement", "label": "Garrison Keep", "tags": ["war", "fortified"], "properties": {"size": "fortress", "governance": "military command"}},
    {"catalog_id": "cat:settlement:cloister_town", "node_type": "Settlement", "label": "Cloister Town", "tags": ["gothic", "dark", "mystery"], "properties": {"size": "town", "governance": "abbey elders"}},
    # Behaviors
    {"catalog_id": "cat:behavior:territorial_scavenger", "node_type": "Behavior", "label": "Territorial Scavenger", "tags": ["animal", "coastal", "non_hostile_first"], "properties": {"preferred_response": "threat_display_then_flee", "territoriality": "high"}},
    {"catalog_id": "cat:behavior:ambush_hunter", "node_type": "Behavior", "label": "Ambush Hunter", "tags": ["predator", "dark", "wilderness"], "properties": {"preferred_response": "stalk_weak_target", "territoriality": "medium"}},
    {"catalog_id": "cat:behavior:wary_trader", "node_type": "Behavior", "label": "Wary Trader", "tags": ["intelligent", "social", "intrigue"], "properties": {"preferred_response": "negotiate_if_beneficial", "territoriality": "low"}},
    {"catalog_id": "cat:behavior:pack_defender", "node_type": "Behavior", "label": "Pack Defender", "tags": ["animal", "social", "wilderness"], "properties": {"preferred_response": "defend_young_or_retreat", "territoriality": "high"}},
    # Faction Archetypes
    {"catalog_id": "cat:fac:trade_guild", "node_type": "FactionArchetype", "label": "Trade Guild", "tags": ["coastal", "intrigue", "economy"], "properties": {"resource_focus": "timber_and_gold", "methods": ["contracts", "tariffs", "patrols"]}},
    {"catalog_id": "cat:fac:outer_brokers", "node_type": "FactionArchetype", "label": "Shadow Brokers", "tags": ["intrigue", "dark", "economy"], "properties": {"resource_focus": "scarce_goods", "methods": ["hoarding", "smuggling", "bribes"]}},
    {"catalog_id": "cat:fac:border_watch", "node_type": "FactionArchetype", "label": "Border Watch", "tags": ["war", "heroic", "order"], "properties": {"resource_focus": "iron_and_provisions", "methods": ["patrols", "fortification", "scouting"]}},
    {"catalog_id": "cat:fac:wild_circle", "node_type": "FactionArchetype", "label": "Wilderness Keepers", "tags": ["exploration", "nature", "heroic"], "properties": {"resource_focus": "herbs_and_trails", "methods": ["warnings", "mediation", "tracking"]}},
    # Magic Traditions
    {"catalog_id": "cat:magic_trad:hearth_warding", "node_type": "MagicTradition", "label": "Hearth Warding", "tags": ["low_magic", "heroic", "gothic"], "properties": {"source_of_power": "blessed tokens and vows", "cost_or_risk": "slow ritual preparation"}},
    {"catalog_id": "cat:magic_trad:tide_craft", "node_type": "MagicTradition", "label": "Tide Craft", "tags": ["coastal", "low_magic", "exploration"], "properties": {"source_of_power": "moon phases and sea salt", "cost_or_risk": "weakened far inland"}},
    {"catalog_id": "cat:magic_trad:high_arcanum", "node_type": "MagicTradition", "label": "High Arcanum", "tags": ["high_magic", "heroic", "urban"], "properties": {"source_of_power": "studied formula and reagents", "cost_or_risk": "expensive components"}},
    {"catalog_id": "cat:magic_trad:ashen_rites", "node_type": "MagicTradition", "label": "Ashen Rites", "tags": ["dark", "gothic", "forbidden"], "properties": {"source_of_power": "remnants and solemn bargains", "cost_or_risk": "social distrust and strain"}},
    # Recipes
    {"catalog_id": "cat:recipe:chitin_buckler", "node_type": "Recipe", "label": "Chitin-Reinforced Guard", "tags": ["coastal", "armor", "crafting"], "properties": {"required_materials": ["cat:material:chitin_plate", "cat:material:salt_timber"], "required_tool": "smith_hammer", "output_item_category": "armor", "base_price": 42}},
    {"catalog_id": "cat:recipe:harbor_salve", "node_type": "Recipe", "label": "Harbor Healing Salve", "tags": ["healing", "consumable", "crafting"], "properties": {"required_materials": ["cat:material:amber_resin", "cat:material:waxed_linen"], "required_tool": "mortar_pestle", "output_item_category": "consumable", "base_price": 18}},
    {"catalog_id": "cat:recipe:iron_tipped_spear", "node_type": "Recipe", "label": "Iron-Tipped Spear", "tags": ["weapon", "crafting", "common"], "properties": {"required_materials": ["cat:material:salt_timber", "cat:material:bog_iron"], "required_tool": "smith_hammer", "output_item_category": "weapon", "base_price": 32}},
]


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
                CREATE TABLE IF NOT EXISTS catalog_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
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
            # Non-destructive v1 -> v2 migration
            existing_cols = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(catalog_entries)").fetchall()
            }
            if "tags_json" not in existing_cols:
                conn.execute("ALTER TABLE catalog_entries ADD COLUMN tags_json TEXT NOT NULL DEFAULT '[]'")
            if "template_version" not in existing_cols:
                conn.execute("ALTER TABLE catalog_entries ADD COLUMN template_version INTEGER NOT NULL DEFAULT 1")
            if "visibility" not in existing_cols:
                conn.execute("ALTER TABLE catalog_entries ADD COLUMN visibility TEXT NOT NULL DEFAULT 'shared'")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_catalog_cat_genre ON catalog_entries(category, genre)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_catalog_type ON catalog_entries(node_type)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_catalog_label ON catalog_entries(label)"
            )
            conn.execute(
                "INSERT OR REPLACE INTO catalog_meta (key, value) VALUES ('schema_version', ?)",
                (str(CATALOG_SCHEMA_VERSION),),
            )
            conn.commit()
            self._initialized = True
        return conn

    def schema_version(self) -> int:
        conn = self._connect()
        try:
            row = conn.execute("SELECT value FROM catalog_meta WHERE key = 'schema_version'").fetchone()
            return int(row["value"]) if row else 1
        finally:
            conn.close()

    def upsert_entries(self, entries: list[dict[str, Any]], *, allow_private_promotion: bool = False) -> int:
        """Upsert catalog entries. Private/local entries are rejected unless explicitly promoted."""
        if not entries:
            return 0
        now = time.time()
        rows = []
        for e in entries:
            cid = str(e.get("catalog_id") or e.get("id") or "").strip()
            if not cid:
                continue
            vis = str(e.get("visibility") or "shared").strip().lower()
            if vis in ("private", "world_local", "local") and not allow_private_promotion:
                # Never auto-promote private or generated world-local entries to shared catalog.
                continue
            ntype = str(e.get("node_type") or e.get("type") or "Item")
            cat = str(e.get("category") or _CATALOG_CATEGORIES.get(ntype, "items"))
            label = str(e.get("label") or cid)
            src = str(e.get("source_document") or "srd")
            genre = str(e.get("genre") or "fantasy").lower()
            props = e.get("properties") if isinstance(e.get("properties"), dict) else {}
            tags = [str(t).strip().lower() for t in (e.get("tags") or []) if str(t).strip()]
            tver = max(1, int(e.get("template_version") or 1))
            rows.append((cid, ntype, cat, label, src, genre, json.dumps(props), json.dumps(tags), tver, vis, now))
        if not rows:
            return 0
        conn = self._connect()
        try:
            conn.executemany(
                """
                INSERT OR REPLACE INTO catalog_entries (
                    catalog_id, node_type, category, label,
                    source_document, genre, properties_json, tags_json,
                    template_version, visibility, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
            return len(rows)
        finally:
            conn.close()

    def seed_curated_fantasy_vocabulary(self) -> int:
        """Idempotently add original curated fantasy taxonomy entries without touching SRD entries."""
        prepared = [
            {
                "catalog_id": item["catalog_id"],
                "node_type": item["node_type"],
                "category": _CATALOG_CATEGORIES[item["node_type"]],
                "label": item["label"],
                "source_document": "noesis_curated_fantasy_v2",
                "genre": "fantasy",
                "tags": item.get("tags", []),
                "properties": item.get("properties", {}),
                "template_version": 1,
                "visibility": "shared",
            }
            for item in CURATED_FANTASY_VOCABULARY
        ]
        return self.upsert_entries(prepared)

    def get_question_taxonomy(self, node_types: list[str] | None = None) -> dict[str, dict[str, Any]]:
        """Return typed question applicability/requiredness metadata."""
        if not node_types:
            return dict(QUESTION_TAXONOMY)
        wanted = {str(t) for t in node_types}
        return {k: v for k, v in QUESTION_TAXONOMY.items() if k in wanted}

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        keys = set(row.keys())
        return {
            "catalog_id": row["catalog_id"],
            "node_type": row["node_type"],
            "category": row["category"],
            "label": row["label"],
            "source_document": row["source_document"],
            "genre": row["genre"],
            "properties": json.loads(row["properties_json"] or "{}"),
            "tags": json.loads(row["tags_json"] or "[]") if "tags_json" in keys else [],
            "template_version": int(row["template_version"] or 1) if "template_version" in keys else 1,
            "visibility": str(row["visibility"] or "shared") if "visibility" in keys else "shared",
        }

    def get(self, catalog_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM catalog_entries WHERE catalog_id = ?",
                (catalog_id,),
            ).fetchone()
            return self._row_to_dict(row) if row is not None else None
        finally:
            conn.close()

    def search(
        self,
        *,
        category: str | None = None,
        node_type: str | None = None,
        genre: str | None = None,
        tags: list[str] | None = None,
        exclude_categories: list[str] | None = None,
        exclude_types: list[str] | None = None,
        query: str = "",
        include_private: bool = False,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if not include_private:
            clauses.append("visibility = 'shared'")
        if category:
            clauses.append("category = ?")
            params.append(category.strip().lower())
        if node_type:
            clauses.append("node_type = ?")
            params.append(node_type.strip())
        if genre:
            clauses.append("genre = ?")
            params.append(genre.strip().lower())
        if exclude_categories:
            ex = [c.strip().lower() for c in exclude_categories if c.strip()]
            if ex:
                placeholders = ",".join("?" for _ in ex)
                clauses.append(f"category NOT IN ({placeholders})")
                params.extend(ex)
        if exclude_types:
            ex_t = [t.strip() for t in exclude_types if t.strip()]
            if ex_t:
                placeholders = ",".join("?" for _ in ex_t)
                clauses.append(f"node_type NOT IN ({placeholders})")
                params.extend(ex_t)
        if query.strip():
            clauses.append("LOWER(label) LIKE ?")
            params.append(f"%{query.strip().lower()}%")
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        # Pull extra rows if tag filtering in Python
        fetch_limit = max(1, min(limit * (4 if tags else 1), 2000))
        params.append(fetch_limit)
        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM catalog_entries{where} ORDER BY label ASC LIMIT ?",
                params,
            ).fetchall()
            out = [self._row_to_dict(r) for r in rows]
            if tags:
                want_tags = {t.strip().lower() for t in tags if t.strip()}
                out = [rec for rec in out if want_tags.intersection(set(rec.get("tags") or []))]
            return out[: max(1, min(limit, 500))]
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
            return {
                "schema_version": CATALOG_SCHEMA_VERSION,
                "total": total,
                "by_category": by_cat,
                "by_genre": by_genre,
            }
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
                    "tags": [default_genre.lower()],
                    "visibility": "shared",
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
            "materials": "sources_material",
            "biomes": "spans_biome",
            "cultures": "shaped_by_culture",
            "recipes": "knows_recipe",
            "magic_traditions": "permits_tradition",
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
                    metadata={
                        "genre": rec["genre"],
                        "category": rec["category"],
                        "template_version": rec.get("template_version", 1),
                    },
                ),
                namespace=world_ns,
                properties={"catalog_id": rec["catalog_id"], **rec["properties"]},
            )
        )
        return rec
