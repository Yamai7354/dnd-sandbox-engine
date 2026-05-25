# AI D&D Engine — Full Project Status Report
*Audit Date: 2026-05-25*

---

## Executive Summary

The AI D&D Engine is a full-stack, locally-hosted tabletop RPG system combining FastAPI, dual LM Studio LLMs, Neo4j graph state, MGL episodic memory, an Obsidian world vault, and a React UI. Eight phases of a planned architecture have been built out, most to a working state. However, several subsystems have stubbed or broken internals behind complete-looking APIs, and the frontend has significant disconnects from live data.

**Current Score: ~72% complete** toward a fully playable, coherent system.

---

## Phase-by-Phase Status

### Phase 1 — Core Architecture ✅ COMPLETE
| Feature | Status |
|---|---|
| FastAPI server | ✅ |
| Dual LLM routing (Desktop / MacBook) | ✅ |
| Obsidian vault reader | ✅ |
| SQLite chat history | ✅ |
| CORS + WebSocket shell | ✅ |

---

### Phase 2 — World State Engine ⚠️ MOSTLY COMPLETE
| Feature | Status |
|---|---|
| Entity schema & ID system | ✅ |
| WorldStateManager (Neo4j Cypher) | ✅ Fixed |
| WorldQueryAPI (Neo4j Cypher) | ✅ Fixed |
| LLM semantic validation (WS-20) | ✅ |
| Event log broadcast (WS-11) | ✅ |
| Snapshot system (vault JSON) | ✅ |
| Metrics aggregator (WS-40/41) | ✅ |
| Referential integrity checker (WS-21) | ⚠️ STUB — always returns True |
| Scheduled events system (WS-61) | ❌ NOT BUILT |
| Lazy loading (WS-71) | ❌ NOT BUILT |

---

### Phase 3 — Community State Engine ⚠️ MOSTLY COMPLETE
| Feature | Status |
|---|---|
| Tension calculator (CO-20) | ✅ |
| Conflict trigger system (CO-21) | ✅ |
| Faction goals generator (CO-10) | ✅ |
| Faction behavior model (CO-11) | ✅ |
| Faction relationship matrix (CO-12) | ⚠️ build_relationship works, but FactionGenerator name→ID resolution just logs intent — edges never created |
| Opportunity generator (CO-30/31/32) | ✅ |
| Time step engine (CO-40) | ✅ |
| Event resolution (CO-41) | ⚠️ Logs behavior but doesn't apply resource/stat consequences |
| DM feedback loop (CO-51) | ❌ No endpoint for DM to resolve conflicts back into state |
| Activity throttling (CO-70) | ✅ |
| Chaos slider (CO-71) | ✅ |

---

### Phase 4 — DM Engine ✅ COMPLETE
| Feature | Status |
|---|---|
| DM pipeline (context → reasoning → narration) | ✅ |
| Intent/reasoning layer (hidden Mistral step) | ✅ |
| MGL episodic memory retrieval | ✅ Fixed |
| MGL episodic ingest after each turn | ✅ New |
| SG-10 theme enforcement (non-blocking) | ✅ |
| Arc context injection | ✅ |
| Neo4j world entity fallback | ✅ |

---

### Phase 5 — Item Forge ⚠️ PARTIAL
| Feature | Status |
|---|---|
| Weapon generator (IG-10/11/12) | ✅ |
| Armor generator (IG-20/21) | ✅ |
| Utility/consumable generator (IG-30/31) | ✅ |
| Narrative hook generator (IG-50/51) | ✅ |
| World rule compliance (IG-40) | ✅ (via global validator) |
| Material generator (IG-60) | ❌ NOT BUILT |
| Modification/upgrade system (IG-61) | ❌ NOT BUILT |
| Condition degradation (IG-62) | ⚠️ Condition field stored but never changes |
| Item→world state effects (IG-71) | ❌ NOT BUILT |
| Item distribution system (IG-80) | ❌ NOT BUILT |
| UI to forge items directly | ❌ No frontend trigger |

---

### Phase 6A — Core Gameplay Systems ⚠️ PARTIAL
| Feature | Status |
|---|---|
| Dice engine (d4–d20, modifiers, crit flags) | ✅ |
| Dice roll UI | ✅ |
| Dice animation (GP-A3) | ❌ CSS only, no animation logic |
| Dynamic map display | ⚠️ STUB — hardcoded markers, not connected to Neo4j |
| Player position tracking | ⚠️ Backend tracks it; map doesn't reflect it |
| Map markers (GP-A12) | ⚠️ Static, not pulled from quest/location data |
| Character card UI (GP-A20) | ⚠️ CardOverlay exists but only via debug button |
| Dynamic stat engine (GP-A21) | ⚠️ InventoryEngine computes modifiers; no live stat display |
| Character image generator (GP-A22) | ❌ ComfyUI stub, deferred |
| Item card display | ⚠️ CardOverlay handles items but no normal trigger |
| Buff/debuff engine (GP-A40) | ❌ NOT BUILT — no duration-based status effects |
| Effect visualization (GP-A41) | ❌ NOT BUILT |
| Event notification push (GP-A60) | ⚠️ NotificationToast component exists, no backend push |
| Cinematic event system (GP-A61) | ❌ NOT BUILT |

---

### Phase 6B — Gameplay Depth ✅ COMPLETE
| Feature | Status |
|---|---|
| Navigation / movement system | ✅ |
| Inventory management | ✅ |
| Equipment slots | ✅ |
| Economy / trading | ✅ |
| Skill check engine | ✅ |
| Journal system | ✅ |
| SQLite game persistence | ✅ |

---

### Phase 7 — Character Generator ⚠️ PARTIAL
| Feature | Status |
|---|---|
| Quick Forge character generation | ✅ |
| Guided interview engine (CG-1/2/3) | ✅ |
| Adaptive LLM questions | ✅ |
| Race/class stat modifiers (CG-11) | ⚠️ Text-only, no actual modifier computation |
| Starting equipment assignment (CG-20) | ⚠️ LLM mentions equipment in backstory but doesn't inject items into inventory |
| Character→DM integration (CG-60) | ❌ Character not saved where DM can reference it |
| Character→gameplay integration (CG-61) | ❌ Interview result never updates inventory/stats |
| Character card output trigger | ⚠️ JSON exists, but no UI card shown after creation |
| Image prompt generator (CG-41) | ❌ ComfyUI deferred |

---

### Phase 8 — Story Generator ⚠️ MOSTLY COMPLETE
| Feature | Status |
|---|---|
| 3-act story arc generator | ✅ |
| Arc context injection to DM | ✅ |
| StoryTracker UI (act progress bar) | ✅ |
| Story arc persistence (restart-safe) | ❌ In-memory only — lost on server restart |
| Arc advance / resolve endpoints | ✅ (backend exists) |
| Arc advance / resolve UI controls | ❌ No buttons in StoryTracker |
| SG-11 boundary/forbidden-directions list | ❌ NOT BUILT |
| Automatic story event logging to journal | ❌ DM responses not linked to arc events |
| Thread evolution (SG-22) | ⚠️ advance_arc works but no auto-trigger based on player actions |

---

## Known Bugs

| # | File | Bug |
|---|---|---|
| B-1 | `time_sim.py:26` | `fac["id"]` — wrong key. Entity shape is `{"properties": {...}}`, so `fac.get("properties", {}).get("id", "")` is correct. Causes AttributeError in faction time ticks. |
| B-2 | `WorldStatus.jsx:22` | Reads `data.tension`, `data.threats`, `data.quests` but `/api/dm/world_view` returns `active_quests`, `factions_status`, `tensions` — always shows fallback defaults. |
| B-3 | `faction_gen.py:133` | Relationship edges between factions are never created — code logs intent but never calls `create_relationship()`. |
| B-4 | `quest_gen.py:3` | Wrong relative import: `from ..core.llm_client` — this file is inside `generators/`, not a sub-package of `core/`. Should be `from core.llm_client`. |
| B-5 | `story_gen.py` | Active arcs are in-memory only. A server restart wipes all arc progress. |
| B-6 | `StoryTracker.jsx:74` | `arc.acts[arc.act]` — arcs from the server return `acts` as `{"1": {...}, "2": {...}}` (string keys) but JavaScript accesses with an integer index. Should be `arc.acts[String(arc.act)]`. |
| B-7 | `WorldStatus.jsx` | `data.active_quests` is an array of objects; `.length` might work, but `data.tensions` is `{"High Tension Zones": []}` not an array, so `data.tensions.length` returns `undefined`. |

---

## Recommended New Features (Phase 9+)

### High Impact / Relatively Easy
1. **Character Sheet Panel** — Display current character stats, HP, equipped items, and class info in the sidebar. Connects CharacterCreator output to visible state.
2. **Story Arc Controls** — Add Advance / Resolve buttons to StoryTracker so the DM/player can progress arcs from the UI.
3. **Item Forge UI Panel** — A dedicated panel to generate weapons/armor/utility items and add them directly to inventory.
4. **Quest Log** — Show active quest opportunities from the world state; allow player to "accept" a quest which pins it to the journal.

### Medium Impact / Requires Design
5. **Combat System (Phase 9)** — Turn-based initiative order, attack rolls, damage resolution, HP tracking. Ties together dice engine + skill checks + inventory modifiers.
6. **NPC Memory via MGL** — When the DM generates an NPC, ingest them into MGL with a namespace. Subsequent interactions retrieve their history.
7. **Reputation System** — Track player standing with each faction (0–100). Affects NPC dialogue tone, shop prices, and quest availability.
8. **Level / XP System** — Award XP for skill check successes, encounters, and resolved arcs. Trigger level-up events.

### Longer Term / Big Features
9. **Dungeon Generator** — Procedural room layouts using map_gen, populating with monsters and items from existing generators.
10. **Weather System** — Dynamic weather that affects travel time, encounter rates, and DM narrative flavor.
11. **World Builder Mode** — A UI to initialize a world (seed a region, generate factions, place settlements) before starting a campaign.
12. **Export / Import Campaign** — Full campaign state (arcs, inventory, journal, character) bundled to a JSON file for saving and sharing.
13. **Multi-session Support** — Named save slots stored in SQLite so multiple campaigns can coexist.

---

## Architecture Notes

- **Neo4j** (port 7687, auth: `neo4j/memorygraphdev`) — world entities (factions, settlements, items, quests)
- **MGL** (port 8080, namespace: `dnd_world_state`) — DM episodic conversation memory
- **SQLite** (`dnd_state.db`) — player inventory, gold, location, journal, chat history
- **Obsidian vault** (`dnd_vault/`) — static world lore, generated location/faction markdown files
- **LM Studio Desktop** (`100.125.58.22:5000`) — story/narration tasks (LLaMA 3 8B)
- **LM Studio MacBook** (`192.168.1.107:1234`) — logic/memory/validation tasks (Mistral 7B)
