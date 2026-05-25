# Phase 11 — World Depth, NPC Memory & Reputation

> _"A world that remembers you."_

---

## 🧠 EPIC NM-1: NPC Memory System

> _"NPCs should know you by now."_

---

### 🎫 NM-1: NPC Memory Namespace

**Description:**
Each generated NPC gets their own MGL namespace (`npc_{id}`) so their history with the player is isolated and retrievable.

**Acceptance Criteria:**
- `POST /namespaces` called for each NPC on generation
- NPC namespace created before any interactions are stored

---

### 🎫 NM-2: Ingest NPC Interactions

**Description:**
When the DM produces dialogue involving a named NPC, ingest the exchange into that NPC's MGL namespace.

**Acceptance Criteria:**
- DM engine detects NPC names in responses (simple name matching against vault)
- Matching exchange ingested to `npc_{id}` namespace
- Subsequent encounters with the same NPC retrieve their history

---

### 🎫 NM-3: NPC Context Injection

**Description:**
Before generating a DM response, retrieve recent history for any NPCs whose names appear in the player input.

**Acceptance Criteria:**
- Up to 3 relevant NPC memory snippets injected into DM context
- NPC refers to past events ("Last time you were here, you helped the baker...")

---

---

## 🏅 EPIC RP-1: Faction Reputation System

---

### 🎫 RP-1: Reputation Schema

**Description:**
Each faction tracks `reputation_with_player` (0–100, starts at 50). Actions affect it: helping a faction's quest +10, attacking their member -20.

**Acceptance Criteria:**
- `reputation_with_player` field on all faction Neo4j nodes
- `POST /api/reputation/update` with `{faction_id, delta, reason}`
- Reputation changes logged to journal

---

### 🎫 RP-2: Reputation Effects

**Description:**
Reputation level affects gameplay: shop prices, NPC dialogue tone, quest availability, whether guards attack on sight.

**Acceptance Criteria:**
- TradingEngine applies reputation discount/markup: 80+ = 10% off, 20– = 20% markup
- DM context injection includes `"Standing with [faction]: Hostile/Neutral/Allied"`
- Quests from hostile factions don't appear in opportunity list

---

### 🎫 RP-3: Reputation UI

**Description:**
Show faction standings in a new Reputation Panel in the sidebar.

**Acceptance Criteria:**
- List of known factions with a color-coded bar (red/yellow/green)
- Updates after relevant player actions

---

---

## 🌍 EPIC WB-1: World Builder Mode

> _"Start a world from scratch."_

---

### 🎫 WB-1: World Initialization Wizard

**Description:**
A guided multi-step UI to create a new campaign world before starting gameplay: name the world, choose tone (dark, heroic, political, etc.), seed starting region, generate 2–3 starting factions.

**Acceptance Criteria:**
- `POST /api/world/initialize` accepts name, tone, region, and faction_count
- Calls `WorldStateManager.initialize_world()`, `FactionGenerator` × N, `MapGenerator` for starting region
- Returns a world summary card

---

### 🎫 WB-2: World Seeding from Vault

**Description:**
Allow importing existing Obsidian vault data (existing factions, locations, NPCs) as the starting world state, writing them to Neo4j.

**Acceptance Criteria:**
- `POST /api/world/seed_from_vault` scans vault markdown files and creates entity nodes for each
- Respects the `type:` frontmatter field for entity classification

---

---

## 📦 EPIC CS-1: Campaign Save/Load

---

### 🎫 CS-1: Campaign Export

**Description:**
Bundle the full campaign state to a portable JSON file: character, inventory, journal, story arcs, reputation, current location, world tick.

**Acceptance Criteria:**
- `GET /api/campaign/export` returns a JSON bundle
- Frontend has a download button

---

### 🎫 CS-2: Campaign Import

**Description:**
Restore a campaign from a previously exported bundle.

**Acceptance Criteria:**
- `POST /api/campaign/import` restores all state
- Current active campaign replaced (with confirmation prompt)

---

### 🎫 CS-3: Multiple Save Slots

**Description:**
Support named save slots stored in SQLite so multiple campaigns can coexist.

**Acceptance Criteria:**
- `GET /api/campaigns` lists save slots with name, date, character name
- Save slot selector in UI before game starts

---
