# Phase 9 — Bug Fixes & Integration Gaps

> _"Make what's built actually work end-to-end."_

---

## 🐛 EPIC BX-1: Critical Bug Fixes

---

### 🎫 BX-1: Fix faction time-tick crash

**File:** `src/core/world_state/time_sim.py:26`

**Description:**
`_resolve_faction_turn()` calls `fac["id"]` but entities returned by `get_entities_by_type` have shape `{"properties": {...}}`. This raises a `KeyError` every time the time advance tick runs factions.

**Fix:**
```python
faction_id = fac.get("properties", {}).get("id", "")
if faction_id:
    action = await self.faction_manager.process_behavior(faction_id)
```

**Acceptance Criteria:**
- `/api/time/advance` completes without error when factions exist in Neo4j

---

### 🎫 BX-2: Fix WorldStatus.jsx wrong response key mapping

**File:** `client/src/components/WorldStatus.jsx:22`

**Description:**
`/api/dm/world_view` returns `{ active_quests, factions_status, tensions }` but the component reads `data.tension`, `data.threats`, `data.quests` — always falls back to hardcoded defaults.

**Fix:**
```javascript
setWorldData({
  globalTension: data.tensions?.["High Tension Zones"]?.length > 0 ? 80 : 40,
  activeThreats: data.factions_status?.length || 0,
  activeQuests: data.active_quests?.length || 0,
  status: 'Synced'
});
```

**Acceptance Criteria:**
- WorldStatus panel reflects live data when API is running

---

### 🎫 BX-3: Fix StoryTracker.jsx integer key mismatch

**File:** `client/src/components/StoryTracker.jsx:74`

**Description:**
Story arcs store acts under string keys `"1"`, `"2"`, `"3"` but the component accesses `arc.acts[arc.act]` using an integer. This makes act descriptions always show `undefined`.

**Fix:**
```javascript
const currentAct = arc.acts?.[String(arc.act)] || {};
```

**Acceptance Criteria:**
- Current act title and description render correctly in the StoryTracker

---

### 🎫 BX-4: Fix faction relationship edges never created

**File:** `src/generators/faction_gen.py:124`

**Description:**
When a faction is generated with relationships to other factions, the code logs the intent but never calls `state_manager.create_relationship()`. Faction relationship graph edges are never written to Neo4j.

**Fix:**
Query Neo4j for existing factions by name and create edges for any that match:
```python
# After apply_patch saves the faction, resolve relationships
for rel in faction.get("relationships", []):
    target_name = rel.get("faction_name", "")
    stance = rel.get("stance", "neutral")
    edge_type = {"allied": "ALLIED_TO", "hostile": "HOSTILE_TOWARDS"}.get(stance, "NEUTRAL_TOWARDS")
    # Find target faction ID by name
    rows = state_manager._run_cypher(
        "MATCH (n {entity_type: 'faction'}) WHERE n.name CONTAINS $name RETURN n.id AS id LIMIT 1",
        name=target_name
    )
    if rows:
        state_manager.create_relationship(faction_id, rows[0]["id"], edge_type)
```

**Acceptance Criteria:**
- Generated factions create typed relationship edges in Neo4j to matching factions
- Relationship matrix is queryable via Cypher

---

### 🎫 BX-5: Fix quest_gen.py import path

**File:** `src/generators/quest_gen.py:3`

**Description:**
Import `from ..core.llm_client import ModelRouter` uses a relative path that assumes `generators/` is a sub-package of `core/`. It is not — both are direct children of `src/`. The server will fail to import OpportunityGenerator.

**Fix:**
```python
from core.llm_client import ModelRouter
from core.world_state.query import WorldQueryAPI
from core.world_state.manager import WorldStateManager
from core.world_state.schema import create_entity_id, EntityType
```

**Acceptance Criteria:**
- OpportunityGenerator imports cleanly at server startup

---

### 🎫 BX-6: Persist story arcs across server restarts

**File:** `src/generators/story_gen.py`, `src/core/game_persistence.py`

**Description:**
`StoryGenerator.active_arcs` is an in-memory list. A server restart wipes all arc progress. Arcs are written to Neo4j but never read back on startup.

**Fix:**
Add `load_story_arcs()` and `save_story_arc()` to `game_persistence.py` (or query Neo4j on startup).
In `routes.py`, after `story_gen` is created, load existing arcs:
```python
# On startup, hydrate in-memory arc list from Neo4j
async def load_arcs():
    rows = query_api._run_cypher(
        "MATCH (n {entity_type: 'story_arc', status: 'active'}) RETURN properties(n) AS props"
    )
    for r in rows:
        story_gen.active_arcs.append(r["props"])
```

**Acceptance Criteria:**
- Active arcs survive a server restart
- StoryTracker shows arcs correctly after restart

---

---

## 🔗 EPIC IX-1: Character Integration

> _"Characters should actually affect gameplay."_

---

### 🎫 IX-1: Save character to SQLite after creation

**Description:**
When a character is created (via interview or quick forge), save it to a `current_character` row in the `CampaignState` SQLite table so the DM and all gameplay systems can reference it.

**Acceptance Criteria:**
- After interview completes, character JSON is saved via `game_persistence`
- `GET /api/character` returns the current character
- Character name and class appear in the UI

---

### 🎫 IX-2: Apply race/class stat modifiers

**Description:**
The character generator returns race and class but never computes actual D&D-style stat modifiers (e.g., Elf +2 DEX, Fighter proficiency with heavy armor). Build a lightweight static modifier table and apply it to the character on creation.

**Acceptance Criteria:**
- Character JSON includes computed `strength`, `dexterity`, `constitution`, `intelligence`, `wisdom`, `charisma` (3–18 range)
- Modifiers are applied to skill checks when the character is loaded

---

### 🎫 IX-3: Auto-populate starting inventory from character class

**Description:**
When interview finishes, call `ItemGenerator` to forge 2–3 class-appropriate starting items and add them to the inventory engine automatically.

**Acceptance Criteria:**
- Fighter starts with a weapon + armor
- Wizard starts with a staff + utility scroll
- Items appear in InventoryPanel after creation

---

### 🎫 IX-4: Inject active character into DM context

**Description:**
Include a brief character summary (name, race, class, key traits) in the DM's world context so the DM can reference the player character by name and tailor responses.

**Acceptance Criteria:**
- DM refers to the character by name in responses
- Character traits influence DM tone/suggestions

---

---

## 🗺️ EPIC IX-2: Map Live Data

---

### 🎫 IX-10: Wire DynamicMap to live player location

**Description:**
`DynamicMap` shows hardcoded markers. The backend tracks `nav_engine.player_location` and has Neo4j location nodes. Wire `GET /api/location` to update the player marker, and query Neo4j for known locations.

**New endpoint:** `GET /api/map/markers` returning list of `{name, x, y, type}` from Neo4j location entities.

**Acceptance Criteria:**
- Player position marker updates on movement
- Known locations (settlements, dungeons) appear as markers pulled from Neo4j

---

### 🎫 IX-11: Add location coordinates to world entities

**Description:**
World entity schema doesn't include x/y coordinates. Add optional `map_x`, `map_y` fields (0–100 percentage) to settlement/dungeon entities so the map can position markers.

**Acceptance Criteria:**
- `map_gen.generate_location()` assigns random-but-reasonable coordinates
- Existing vault location files can have coordinates added

---

---

## 🔔 EPIC IX-3: Notification System

---

### 🎫 IX-20: Push notifications via WebSocket

**Description:**
`NotificationToast` exists but has no data source. The WebSocket at `/api/ws/state` is already open. Push notification events over it when significant things happen (item acquired, conflict triggered, arc advanced).

Add a helper in `routes.py`:
```python
async def push_notification(title: str, message: str, type: str = "info"):
    await broadcast_state({"notification": {"title": title, "message": message, "type": type}})
```

Call it after inventory adds, conflict triggers, and arc events.

**Acceptance Criteria:**
- Item acquisition shows a toast notification
- Conflict events push a warning toast
- NotificationToast component reads from WebSocket state

---

---

## 🎭 EPIC IX-4: Story Arc UI Controls

---

### 🎫 IX-30: Add Advance / Resolve buttons to StoryTracker

**Description:**
Backend has `/api/story/advance_arc` and `/api/story/resolve_arc` endpoints... wait — these don't exist yet. Add them and add UI controls.

**New backend endpoints:**
- `POST /api/story/advance/{arc_id}` → calls `story_gen.advance_arc(arc_id)`
- `POST /api/story/resolve/{arc_id}` → calls `story_gen.resolve_arc(arc_id)`

**Frontend:** Add small "Advance →" and "Resolve ✓" buttons per arc in StoryTracker.

**Acceptance Criteria:**
- Player/DM can advance an arc to the next act from the UI
- Resolved arcs disappear from the active list

---
