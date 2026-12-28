# D&D Knowledge Graph Contracts

Canonical schema for the hub-and-spoke knowledge graph implemented in
[`src/core/memory/contracts.py`](../src/core/memory/contracts.py) and seeded by
[`scripts/seed_kg.py`](../scripts/seed_kg.py).

## Topology (logical contract, not all runtime links)

**F3 checkpoint note:** the logical catalog namespace below is the original graph contract. Current reference fantasy data also resides in a dedicated relational `catalog.db`; [content authoring](content-authoring.md) describes template/instance ownership. The [architecture atlas](release-architecture-atlas.md) and [durable postcommit runtime](postcommit-runtime.md) describe current canonical-vs-projection paths. A KG graph row does not by itself authorize a gameplay mutation.

Shared reference data (`dnd:catalog`) stays separate from mutable world and
campaign state (`dnd:world:*`, `dnd:campaign:*`), so spawning a monster or
granting an item links to a catalog template without duplicating the full
bestiary into every world.

```mermaid
flowchart LR
    subgraph Hub["dnd:hub"]
        H["dnd hub"]
    end

    subgraph World["dnd:world:default"]
        W["World (default)"]
        FAC["Factions"]
        NPC["NPCs"]
        CHR["Characters"]
        QST["Quests"]
        QS["Story"]
        QD["Side"]
        QF["Faction"]
    end

    subgraph Catalog["dnd:catalog (shared reference)"]
        CAT["Catalog Hub"]
        MON["Monsters"]
        EQ["Equipment"]
        IT["Items"]
        WP["Weapons"]
        AR["Armor"]
        MAG["Magic (Spells)"]
        SK["Skills & Conditions"]
        CLS["Classes & Races"]
        FTH["Feats & Backgrounds"]
        ARC["Archetypes"]
    end

    H -->|"has_world"| W
    H -->|"has_category"| CAT

    W -->|"has_category"| FAC
    W -->|"has_category"| NPC
    W -->|"has_category"| CHR
    W -->|"has_category"| QST
    QST -->|"has_category"| QS
    QST -->|"has_category"| QD
    QST -->|"has_category"| QF

    CAT -->|"has_category"| MON
    CAT -->|"has_category"| EQ
    EQ -->|"has_category"| IT
    EQ -->|"has_category"| WP
    EQ -->|"has_category"| AR
    CAT -->|"has_category"| MAG
    CAT -->|"has_category"| SK
    CAT -->|"has_category"| CLS
    CAT -->|"has_category"| FTH
    CAT -->|"has_category"| ARC

    CHR -.->|"equipped_with / instance_of"| EQ
    CHR -.->|"knows_magic"| MAG
    CHR -.->|"knows_skill"| SK
    W -.->|"instance_of"| MON
```

## Namespaces

The topology above describes the catalog and world schema. Catalog reference links and private NPC scopes do not imply a running equipment, combat, or NPC simulation. The catalog is seeded per campaign KG database, not a separate global database.

Every namespace must start with `dnd:` (enforced by `is_allowed_namespace`).
Qdrant collections must start with `dnd_` (default `dnd_kgk_768`), never
`kgk_*` or `ape*`.

| Namespace | Purpose |
| :--- | :--- |
| `dnd:hub` | Root hub linking worlds and the shared catalog. |
| `dnd:catalog` | Immutable reference data: monsters, equipment, spells, skills, conditions, classes, races, feats, backgrounds, archetypes. |
| `dnd:world:<id>` | World-level factions, NPCs, characters, quests (`story`/`side`/`faction`), and world lorebook entries. |
| `dnd:campaign:<id>` | Play session turns and mutable campaign events. |
| `dnd:npc:<campaign>:<npc>` | Private per-NPC memory scoped inside a campaign. |

## Third-Party Ruleset Switch

Every catalog node carries `source_document` (e.g., `aidedd`, `roll20`,
`dndbeyond`, `srd-2014`, `srd-2024`, `a5e`, `tob`) and `is_third_party`.
Third-party sources are **excluded by default** and opted into with
`--include-third-party`.

## Seeding Commands

```powershell
# 1. Seed from local CSV/TSV datasets (offline, idempotent)
uv run --no-sync python scripts/seed_kg.py

# 2. Download clean SRD JSON (5e-bits + Open5e SRD feats/backgrounds) and seed
uv run --no-sync python scripts/seed_kg.py --fetch-srd

# 3. Also include optional Open5e third-party sets (A5e, Tome of Beasts, etc.)
uv run --no-sync python scripts/seed_kg.py --fetch-srd --include-third-party

# 4. Preview counts without writing kgk.db
uv run --no-sync python scripts/seed_kg.py --dry-run
```

Raw datasets under `docs/datasets/*.csv`, `docs/datasets/*.tsv`, and
`docs/datasets/srd/` are gitignored. `over_one_mil_chars.csv` (1.2M rows,
289 MB) is intentionally **not** loaded into KGK or Qdrant.

## Dataset Compatibility

All default seeded datasets use **D&D 5e (2014 SRD-compatible) mechanics**, so
monsters, weapons, armor, spells, skills, conditions, classes, races, feats,
and backgrounds share the same core math (AC, HP, CR, damage dice, ability
scores, DCs):

| Source | Role | Setting-Agnostic? |
| :--- | :--- | :---: |
| `aidedd_blocks2.csv` | Monsters (762) | Yes |
| `roll_20_items.csv` + `dndbeyond_equips.csv` | Equipment, weapons, armor, magic items, gold prices | Yes |
| `dnd_chars_unique.tsv` | Sampled character/NPC archetypes (default 25; PII cols stripped) | Yes |
| `5e-bits/5e-database` (`src/2014/en`) | Spells, skills, conditions, classes, races | Yes |
| Open5e v2 (`feats`, `backgrounds`) | Feats & backgrounds (`--include-third-party` gates `a5e`/`tob*`) | Yes |

Because these datasets are **setting-agnostic**, they do not force Forgotten
Realms or any pre-baked lore. The [`Story Director`](story-director.md) creates
the world, factions, NPCs, secrets, and quests tailored to each campaign while
pulling real mechanics from `dnd:catalog`.

## Runtime Projection and Viewer

```mermaid
flowchart LR
    Seed["seed_kg.py"] --> Contracts["KGNodeContract / KGEdgeContract"]
    World["World generator / Director"] --> Contracts
    Contracts --> Hub["CampaignMemoryHub"]
    Player["Admitted episode"] --> Hub
    Hub --> DB[("kgk.db")]
    DB --> Export["NetworkX graph.json"]
    Export --> Stats["GET /api/v2/kg/stats"]
    Export --> Viewer["GET /api/v2/kg/view"]
    Hub -.-> Vector[("Qdrant semantic index")]
```

The default overview is a synthetic connected hub-and-spoke summary with
counts from graph.json (its world label is currently hardcoded to default).
Other filters show selected projected nodes/edges: world, catalog, monsters,
equipment, magic, episodes, all. The viewer uses capped connected selection,
inline PyVis resources, and tooltips. It is a developer inspection view,
not a player discovery map; properties can include secrets.

Episode writes preserve hub and catalog during projection. In contrast,
world contract ingestion with explicit export namespaces can regenerate only
the configured world/campaign view. A generated world_id that differs from
the active scope may not appear. The graph projection can therefore be
incomplete; inspect the scoped KG data rather than treating the viewer as
the authoritative state. Runtime faction changes are not automatically
re-ingested and NPC private scopes are available but not actively used by
the DM turn route.
