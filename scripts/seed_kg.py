"""Idempotent Knowledge Graph seeder for the D&D sandbox engine.

Loads:
- Hub & world skeleton matching docs/kg-contracts.md
- Local datasets under docs/datasets/:
    - aidedd_blocks2.csv      -> Monsters (dnd:catalog)
    - roll_20_items.csv       -> Equipment / Items / Weapons / Armor (dnd:catalog)
    - dndbeyond_equips.csv    -> Gold prices & weights enriched onto items
    - dnd_chars_unique.tsv    -> Small clean sample of Archetypes (PII cols dropped)
- Optional cached SRD JSON under docs/datasets/srd/ (--fetch-srd to download):
    - 5e-bits SRD JSON (spells, skills, conditions, classes, races)
    - Open5e v2 (feats, backgrounds; third-party sets gated by --include-third-party)

Usage:
    uv run --no-sync python scripts/seed_kg.py
    uv run --no-sync python scripts/seed_kg.py --fetch-srd
    uv run --no-sync python scripts/seed_kg.py --fetch-srd --include-third-party
    uv run --no-sync python scripts/seed_kg.py --dry-run
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.memory.contracts import (
    CATALOG_NAMESPACE,
    HUB_NAMESPACE,
    KGEdgeContract,
    NodeType,
    RelationType,
    is_source_enabled,
    world_namespace,
)
from core.memory.hub import CampaignMemoryHub

FIVE_E_RAW_BASE = (
    "https://raw.githubusercontent.com/5e-bits/5e-database/main/src/2014/en"
)
SRD_FILES: dict[str, str] = {
    "spells": "5e-SRD-Spells.json",
    "skills": "5e-SRD-Skills.json",
    "conditions": "5e-SRD-Conditions.json",
    "classes": "5e-SRD-Classes.json",
    "races": "5e-SRD-Races.json",
}
OPEN5E_V2_BASE = "https://api.open5e.com/v2"
OPEN5E_ENDPOINTS: tuple[str, ...] = ("feats", "backgrounds")
OPEN5E_THIRD_PARTY_DOCS: frozenset[str] = frozenset({"a5e", "tob", "tob2", "tob3"})

# Never ingest tracking/PII columns from character datasets
_DROPPED_CHAR_COLS = frozenset({"ip", "finger", "hash", "date", "country", "countryCode"})


def _slug(raw: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "-" for ch in (raw or "").strip())
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned.strip("-").lower() or "unknown"


def _clip(text: Any, limit: int = 400) -> str:
    return " ".join(str(text or "").split())[:limit]


def _make_edge(
    *,
    subject_key: str,
    subject_label: str,
    subject_type: NodeType,
    relation: RelationType,
    object_key: str,
    object_label: str,
    object_type: NodeType,
    namespace: str,
    source_document: str = "seed",
    properties: dict[str, Any] | None = None,
) -> KGEdgeContract:
    return KGEdgeContract(
        subject_key=subject_key,
        subject_label=subject_label[:160],
        subject_type=subject_type,
        relation=relation,
        object_key=object_key,
        object_label=object_label[:160],
        object_type=object_type,
        namespace=namespace,
        source_document=source_document,
        properties=properties or {},
    )


# ---------------------------------------------------------------------------
# Skeleton Edges
# ---------------------------------------------------------------------------


def build_skeleton_edges(world_id: str) -> list[KGEdgeContract]:
    w_ns = world_namespace(world_id)
    edges: list[KGEdgeContract] = [
        _make_edge(
            subject_key="hub:dnd",
            subject_label="dnd hub",
            subject_type=NodeType.HUB,
            relation=RelationType.HAS_WORLD,
            object_key=f"world:{world_id}",
            object_label=f"World: {world_id}",
            object_type=NodeType.WORLD,
            namespace=HUB_NAMESPACE,
        ),
        _make_edge(
            subject_key="hub:dnd",
            subject_label="dnd hub",
            subject_type=NodeType.HUB,
            relation=RelationType.HAS_CATEGORY,
            object_key="cat:catalog",
            object_label="Shared Catalog",
            object_type=NodeType.CATEGORY,
            namespace=HUB_NAMESPACE,
        ),
    ]

    # World categories matching the diagram
    for cat_key, cat_label in (
        ("factions", "Factions"),
        ("npcs", "NPCs"),
        ("characters", "Characters"),
        ("quests", "Quests"),
    ):
        edges.append(
            _make_edge(
                subject_key=f"world:{world_id}",
                subject_label=f"World: {world_id}",
                subject_type=NodeType.WORLD,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"cat:{world_id}:{cat_key}",
                object_label=cat_label,
                object_type=NodeType.CATEGORY,
                namespace=w_ns,
            )
        )
    for sub_key, sub_label in (("story", "Story Quests"), ("side", "Side Quests"), ("faction", "Faction Quests")):
        edges.append(
            _make_edge(
                subject_key=f"cat:{world_id}:quests",
                subject_label="Quests",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"cat:{world_id}:quests:{sub_key}",
                object_label=sub_label,
                object_type=NodeType.CATEGORY,
                namespace=w_ns,
            )
        )

    # Shared catalog categories
    for cat_key, cat_label in (
        ("monsters", "Monsters"),
        ("equipment", "Equipment"),
        ("magic", "Magic"),
        ("skills", "Skills"),
        ("conditions", "Conditions"),
        ("classes", "Classes"),
        ("races", "Races"),
        ("feats", "Feats"),
        ("backgrounds", "Backgrounds"),
        ("archetypes", "Archetypes"),
    ):
        edges.append(
            _make_edge(
                subject_key="cat:catalog",
                subject_label="Shared Catalog",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"cat:catalog:{cat_key}",
                object_label=cat_label,
                object_type=NodeType.CATEGORY,
                namespace=CATALOG_NAMESPACE,
            )
        )
    for sub_key, sub_label in (("items", "Items"), ("weapons", "Weapons"), ("armor", "Armor")):
        edges.append(
            _make_edge(
                subject_key="cat:catalog:equipment",
                subject_label="Equipment",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"cat:catalog:{sub_key}",
                object_label=sub_label,
                object_type=NodeType.CATEGORY,
                namespace=CATALOG_NAMESPACE,
            )
        )
    return edges


# ---------------------------------------------------------------------------
# Local Dataset Loaders
# ---------------------------------------------------------------------------


def load_monsters_csv(path: Path) -> list[KGEdgeContract]:
    if not path.exists():
        return []
    edges: list[KGEdgeContract] = []
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            name = _clip(row.get("name"), 120)
            if not name:
                continue
            key = f"monster:{_slug(name)}"
            props = {
                "size": row.get("size", ""),
                "type": row.get("type", ""),
                "alignment": row.get("alignment", ""),
                "languages": row.get("languages", ""),
                "ac": row.get("ac", ""),
                "hp": row.get("hp", ""),
                "cr": row.get("cr", ""),
                "speed": row.get("speed", ""),
                "fly": row.get("fly", ""),
                "swim": row.get("swim", ""),
                "senses": row.get("senses", ""),
                "abilities": {
                    "str": row.get("strength", ""),
                    "dex": row.get("dex", ""),
                    "con": row.get("con", ""),
                    "int": row.get("intel", ""),
                    "wis": row.get("wis", ""),
                    "cha": row.get("cha", ""),
                },
                "traits": _clip(row.get("attributes"), 600),
                "actions": _clip(row.get("actions"), 800),
                "legendary_actions": _clip(row.get("legendary_actions"), 600),
                "book_source": row.get("source", ""),
            }
            edges.append(
                _make_edge(
                    subject_key="cat:catalog:monsters",
                    subject_label="Monsters",
                    subject_type=NodeType.CATEGORY,
                    relation=RelationType.HAS_CATEGORY,
                    object_key=key,
                    object_label=name.title(),
                    object_type=NodeType.MONSTER,
                    namespace=CATALOG_NAMESPACE,
                    source_document="aidedd",
                    properties=props,
                )
            )
    return edges


def _load_price_index(path: Path) -> dict[str, dict[str, str]]:
    prices: dict[str, dict[str, str]] = {}
    if not path.exists():
        return prices
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            name = (row.get("Name") or "").strip().lower()
            if not name:
                continue
            prices[name] = {
                "price_gp": (row.get("Price (golds)") or "").strip(),
                "weight_lbs": (row.get("Weight (lbs)") or "").strip(),
                "type1": (row.get("Type1") or "").strip(),
                "type2": (row.get("Type2") or "").strip(),
            }
    return prices


def _classify_equipment(raw_type: str, damage: str, ac: str) -> tuple[str, str, NodeType]:
    low = (raw_type or "").lower()
    if "weapon" in low or damage:
        return "cat:catalog:weapons", "Weapons", NodeType.WEAPON
    if "armor" in low or "shield" in low or ac:
        return "cat:catalog:armor", "Armor", NodeType.ARMOR
    return "cat:catalog:items", "Items", NodeType.ITEM


def load_equipment_csvs(roll20_path: Path, dndbeyond_path: Path) -> list[KGEdgeContract]:
    prices = _load_price_index(dndbeyond_path)
    if not roll20_path.exists():
        return []
    edges: list[KGEdgeContract] = []
    seen_keys: set[str] = set()
    with roll20_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            name = _clip(row.get("item"), 120)
            if not name:
                continue
            cat_key, cat_label, node_type = _classify_equipment(
                row.get("type", ""), row.get("damage", ""), row.get("ac", "")
            )
            key = f"{node_type.value.lower()}:{_slug(name)}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            extra = prices.get(name.lower(), {})
            props = {
                "item_type": row.get("type", ""),
                "rarity": row.get("item_rarity", ""),
                "weight": row.get("weight", "") or extra.get("weight_lbs", ""),
                "price_gp": extra.get("price_gp", ""),
                "attunement": row.get("attunement", ""),
                "damage": row.get("damage", ""),
                "damage_type": row.get("damage_type", ""),
                "range": row.get("range", ""),
                "ac": row.get("ac", ""),
                "properties": row.get("properties", ""),
                "modifiers": row.get("modifiers", ""),
                "details": _clip(row.get("details") or row.get("notes"), 600),
            }
            edges.append(
                _make_edge(
                    subject_key=cat_key,
                    subject_label=cat_label,
                    subject_type=NodeType.CATEGORY,
                    relation=RelationType.HAS_CATEGORY,
                    object_key=key,
                    object_label=name.title(),
                    object_type=node_type,
                    namespace=CATALOG_NAMESPACE,
                    source_document="roll20",
                    properties=props,
                )
            )
    return edges


def load_archetypes_tsv(path: Path, *, limit: int = 25) -> list[KGEdgeContract]:
    if not path.exists() or limit <= 0:
        return []
    edges: list[KGEdgeContract] = []
    seen_labels: set[str] = set()
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            for col in _DROPPED_CHAR_COLS:
                row.pop(col, None)
            race = _clip(row.get("processedRace") or row.get("race"), 40)
            cls = _clip(row.get("justClass"), 40)
            sub = _clip(row.get("subclass"), 50)
            lvl = _clip(row.get("level"), 10)
            if not race or not cls:
                continue
            label = f"{race} {cls} {lvl}".strip()
            if sub:
                label = f"{label} ({sub})"
            if label in seen_labels:
                continue
            seen_labels.add(label)
            key = f"archetype:{_slug(label)}"
            props = {
                "race": race,
                "class": cls,
                "subclass": sub,
                "level": lvl,
                "background": row.get("background", ""),
                "alignment": row.get("processedAlignment") or row.get("alignment", ""),
                "hp": row.get("HP", ""),
                "ac": row.get("AC", ""),
                "abilities": {
                    "str": row.get("Str", ""),
                    "dex": row.get("Dex", ""),
                    "con": row.get("Con", ""),
                    "int": row.get("Int", ""),
                    "wis": row.get("Wis", ""),
                    "cha": row.get("Cha", ""),
                },
                "skills": row.get("skills", ""),
                "weapons": row.get("processedWeapons") or row.get("weapons", ""),
                "spells": _clip(row.get("processedSpells") or row.get("spells"), 300),
                "casting_stat": row.get("castingStat", ""),
            }
            edges.append(
                _make_edge(
                    subject_key="cat:catalog:archetypes",
                    subject_label="Archetypes",
                    subject_type=NodeType.CATEGORY,
                    relation=RelationType.HAS_CATEGORY,
                    object_key=key,
                    object_label=label,
                    object_type=NodeType.ARCHETYPE,
                    namespace=CATALOG_NAMESPACE,
                    source_document="dnd-chars-unique",
                    properties=props,
                )
            )
            if len(edges) >= limit:
                break
    return edges


# ---------------------------------------------------------------------------
# Optional SRD & Open5e Fetching / Loading
# ---------------------------------------------------------------------------


def _download_json(url: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "dnd-sandbox-seeder/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_srd_cache(srd_dir: Path, *, include_third_party: bool = False) -> None:
    srd_dir.mkdir(parents=True, exist_ok=True)
    for name, filename in SRD_FILES.items():
        url = f"{FIVE_E_RAW_BASE}/{filename}"
        print(f"[fetch] {name} <- {url}")
        data = _download_json(url)
        (srd_dir / f"srd_{name}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")

    for ep in OPEN5E_ENDPOINTS:
        results: list[dict[str, Any]] = []
        url: str | None = f"{OPEN5E_V2_BASE}/{ep}/?limit=200"
        while url:
            print(f"[fetch] open5e {ep} <- {url}")
            page = _download_json(url)
            for item in page.get("results", []):
                doc_key = str((item.get("document") or {}).get("key") or "srd-2014").lower()
                if not is_source_enabled(doc_key, include_third_party=include_third_party):
                    continue
                results.append(item)
            url = page.get("next")
            if len(results) >= 1000:
                break
        (srd_dir / f"open5e_{ep}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


def load_srd_cache(srd_dir: Path, *, include_third_party: bool = False) -> list[KGEdgeContract]:
    if not srd_dir.exists():
        return []
    edges: list[KGEdgeContract] = []

    def _read(filename: str) -> list[dict[str, Any]]:
        p = srd_dir / filename
        if not p.exists():
            return []
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []

    for sp in _read("srd_spells.json"):
        name = _clip(sp.get("name"), 120)
        if not name:
            continue
        desc = " ".join(sp.get("desc") or [])
        edges.append(
            _make_edge(
                subject_key="cat:catalog:magic",
                subject_label="Magic",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"spell:{_slug(name)}",
                object_label=name,
                object_type=NodeType.MAGIC,
                namespace=CATALOG_NAMESPACE,
                source_document="srd-2014",
                properties={
                    "level": sp.get("level"),
                    "school": (sp.get("school") or {}).get("name", ""),
                    "casting_time": sp.get("casting_time", ""),
                    "range": sp.get("range", ""),
                    "duration": sp.get("duration", ""),
                    "components": sp.get("components", []),
                    "desc": _clip(desc, 800),
                },
            )
        )

    for sk in _read("srd_skills.json"):
        name = _clip(sk.get("name"), 80)
        if not name:
            continue
        edges.append(
            _make_edge(
                subject_key="cat:catalog:skills",
                subject_label="Skills",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"skill:{_slug(name)}",
                object_label=name,
                object_type=NodeType.SKILL,
                namespace=CATALOG_NAMESPACE,
                source_document="srd-2014",
                properties={
                    "ability": (sk.get("ability_score") or {}).get("name", ""),
                    "desc": _clip(" ".join(sk.get("desc") or []), 500),
                },
            )
        )

    for cond in _read("srd_conditions.json"):
        name = _clip(cond.get("name"), 80)
        if not name:
            continue
        edges.append(
            _make_edge(
                subject_key="cat:catalog:conditions",
                subject_label="Conditions",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"condition:{_slug(name)}",
                object_label=name,
                object_type=NodeType.CONDITION,
                namespace=CATALOG_NAMESPACE,
                source_document="srd-2014",
                properties={"desc": _clip(" ".join(cond.get("desc") or []), 600)},
            )
        )

    for cls in _read("srd_classes.json"):
        name = _clip(cls.get("name"), 80)
        if not name:
            continue
        edges.append(
            _make_edge(
                subject_key="cat:catalog:classes",
                subject_label="Classes",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"class:{_slug(name)}",
                object_label=name,
                object_type=NodeType.CLASS,
                namespace=CATALOG_NAMESPACE,
                source_document="srd-2014",
                properties={
                    "hit_die": cls.get("hit_die"),
                    "saving_throws": [s.get("name", "") for s in (cls.get("saving_throws") or [])],
                },
            )
        )

    for race in _read("srd_races.json"):
        name = _clip(race.get("name"), 80)
        if not name:
            continue
        edges.append(
            _make_edge(
                subject_key="cat:catalog:races",
                subject_label="Races",
                subject_type=NodeType.CATEGORY,
                relation=RelationType.HAS_CATEGORY,
                object_key=f"race:{_slug(name)}",
                object_label=name,
                object_type=NodeType.RACE,
                namespace=CATALOG_NAMESPACE,
                source_document="srd-2014",
                properties={
                    "speed": race.get("speed"),
                    "size": race.get("size", ""),
                    "alignment": _clip(race.get("alignment", ""), 200),
                },
            )
        )

    for ep, cat_key, cat_label, ntype in (
        ("feats", "cat:catalog:feats", "Feats", NodeType.FEAT),
        ("backgrounds", "cat:catalog:backgrounds", "Backgrounds", NodeType.BACKGROUND),
    ):
        for item in _read(f"open5e_{ep}.json"):
            name = _clip(item.get("name"), 120)
            if not name:
                continue
            doc_key = str((item.get("document") or {}).get("key") or "srd-2014").lower()
            if not is_source_enabled(doc_key, include_third_party=include_third_party):
                continue
            edges.append(
                _make_edge(
                    subject_key=cat_key,
                    subject_label=cat_label,
                    subject_type=NodeType.CATEGORY,
                    relation=RelationType.HAS_CATEGORY,
                    object_key=f"{ntype.value.lower()}:{_slug(name)}:{_slug(doc_key)}",
                    object_label=name,
                    object_type=ntype,
                    namespace=CATALOG_NAMESPACE,
                    source_document=doc_key,
                    properties={
                        "desc": _clip(item.get("desc", ""), 800),
                        "document_name": (item.get("document") or {}).get("display_name", doc_key),
                    },
                )
            )
    return edges


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def collect_seed_edges(
    *,
    datasets_dir: Path,
    world_id: str = "default",
    archetype_limit: int = 25,
    include_third_party: bool = False,
) -> tuple[list[KGEdgeContract], dict[str, int]]:
    counts: dict[str, int] = {}
    edges: list[KGEdgeContract] = []

    skel = build_skeleton_edges(world_id)
    counts["skeleton"] = len(skel)
    edges.extend(skel)

    monsters = load_monsters_csv(datasets_dir / "aidedd_blocks2.csv")
    counts["monsters"] = len(monsters)
    edges.extend(monsters)

    equipment = load_equipment_csvs(
        datasets_dir / "roll_20_items.csv",
        datasets_dir / "dndbeyond_equips.csv",
    )
    counts["equipment"] = len(equipment)
    edges.extend(equipment)

    archetypes = load_archetypes_tsv(datasets_dir / "dnd_chars_unique.tsv", limit=archetype_limit)
    counts["archetypes"] = len(archetypes)
    edges.extend(archetypes)

    srd = load_srd_cache(datasets_dir / "srd", include_third_party=include_third_party)
    counts["srd_and_open5e"] = len(srd)
    edges.extend(srd)

    return edges, counts


def _edges_to_catalog_entries(edges: list[KGEdgeContract]) -> list[dict[str, Any]]:
    """Convert ``dnd:catalog`` ``KGEdgeContract`` items into relational ``CatalogDB`` rows."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for e in edges:
        if e.namespace != CATALOG_NAMESPACE:
            continue
        if e.object_type in (NodeType.HUB, NodeType.CATEGORY):
            continue
        cid = str(e.object_key or "").strip()
        if not cid or cid in seen:
            continue
        seen.add(cid)
        out.append(
            {
                "catalog_id": cid,
                "node_type": e.object_type.value if hasattr(e.object_type, "value") else str(e.object_type),
                "label": e.object_label,
                "source_document": e.source_document or "srd",
                "genre": str((e.properties or {}).get("genre") or "fantasy").lower(),
                "properties": dict(e.properties or {}),
                "visibility": "shared",
            }
        )
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the D&D catalog.db and lean KGK world skeleton idempotently.")
    parser.add_argument("--campaign-id", default="default")
    parser.add_argument("--world-id", default="default")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--datasets-dir", default="docs/datasets")
    parser.add_argument("--archetypes", type=int, default=25)
    parser.add_argument(
        "--catalog-mode",
        choices=("sql", "kg"),
        default="sql",
        help="Where to write static catalog entries: 'sql' (<data-dir>/catalog.db, default) or legacy 'kg'.",
    )
    parser.add_argument("--fetch-srd", action="store_true", help="Download SRD + Open5e JSON cache first.")
    parser.add_argument(
        "--include-third-party",
        action="store_true",
        help="Opt into third-party Open5e sources (e.g. A5e, Tome of Beasts).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate contracts and print counts only.")
    args = parser.parse_args()

    datasets_dir = Path(args.datasets_dir)
    if args.fetch_srd:
        fetch_srd_cache(datasets_dir / "srd", include_third_party=args.include_third_party)

    edges, counts = collect_seed_edges(
        datasets_dir=datasets_dir,
        world_id=args.world_id,
        archetype_limit=args.archetypes,
        include_third_party=args.include_third_party,
    )
    catalog_entries = _edges_to_catalog_entries(edges)
    kg_edges = edges if args.catalog_mode == "kg" else [e for e in edges if e.namespace != CATALOG_NAMESPACE]
    print(
        f"[seed] mode={args.catalog_mode} prepared: "
        f"kg_edges={len(kg_edges)}, catalog_entries={len(catalog_entries)}, counts={counts}"
    )
    if args.dry_run:
        return 0

    if args.catalog_mode == "sql":
        from core.catalog_db import CatalogDB

        cat_path = Path(args.data_dir) / "catalog.db"
        cdb = CatalogDB(db_path=cat_path)
        n_cat = cdb.upsert_entries(catalog_entries)
        n_curated = cdb.seed_curated_fantasy_vocabulary()
        print(f"[seed] Catalog SQL updated: path={cat_path}, upserted={n_cat}, curated_v2={n_curated}")

    hub = CampaignMemoryHub(args.campaign_id, data_root=args.data_dir, qdrant_url="")
    try:
        scope = hub.issue_campaign(args.world_id)
        export_ns = (
            [HUB_NAMESPACE, CATALOG_NAMESPACE, scope.world_ns, scope.campaign_ns]
            if args.catalog_mode == "kg"
            else [HUB_NAMESPACE, scope.world_ns, scope.campaign_ns]
        )
        inserted, skipped = hub.ingest_contract_edges(
            kg_edges,
            export_namespaces=export_ns,
        )
        print(
            f"[seed] KG done for campaign='{args.campaign_id}' world='{args.world_id}': "
            f"inserted={inserted}, skipped={skipped}, graph={hub.graph_path}"
        )
    finally:
        hub.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
