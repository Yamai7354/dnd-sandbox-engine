# AI D&D Engine — Audit Report

> Historical v1 audit. This report references removed endpoints and modules.
> See [current v2 documentation](docs/README.md) and [sandbox readiness](docs/sandbox-readiness.md) for current source findings.

**Date:** 2026-05-25
**Scope:** Full-stack review of backend (FastAPI + LLM routing + Neo4j/MGL), frontend (React), and gameplay loop.

---

## 1. Executive Summary

The engine is **functionally complete through Phase 11** — characters, combat, factions, NPCs, story arcs, reputation, world building, and save/load all work end-to-end. The recent user-friendliness pass cleaned the most visible jargon.

However, there are **three categories of issues** worth your attention:

1. **Mechanical disconnects** — systems exist in isolation but don't talk to each other (e.g. equipped weapons don't affect combat damage).
2. **Performance / UX rough edges** — DM responses block for 5-15s with no streaming, DungeonMaster is rebuilt on every request, multiple LLM calls per turn.
3. **Gameplay depth gaps** — the actual moment-to-moment "what do I do?" loop is thin: there's only `Attack` or `Flee` in combat, no spells, no item use, no structured NPC dialogue.

The good news: **most fixes are small** and high-leverage. Below is the full list, ranked.

---

## 2. Critical Bugs

### 2.1 Equipped weapons don't affect combat damage
**Severity:** High — breaks the whole loot-as-progression loop.

- [`client/src/components/CombatPanel.jsx:89`](client/src/components/CombatPanel.jsx:89) hardcodes `weapon_damage_sides: 6` on every player attack.
- [`src/core/combat/engine.py:83`](src/core/combat/engine.py:83) sets the player participant's `damage_sides` to `6` regardless of equipped weapon.
- The InventoryEngine has no `damage_sides` or `damage_dice` field on weapons, so even if combat read it, there's nothing to read.

**Fix:** Add `damage_dice` (string like `"1d8"`) to `InventoryItem` for weapons; `CombatEngine._build_player_participant` should read the equipped main_hand weapon's dice; CombatPanel should send the equipped weapon's value (or omit, letting backend resolve).

### 2.2 DungeonMaster instantiated on every `/api/ask`
**Severity:** Medium — wastes resources and adds latency.

[`src/api/routes.py:149`](src/api/routes.py:149) builds a fresh `DungeonMaster(vault, llm_router, neo_driver, mgl_url)` for every player message. The constructor is cheap but it's repeated for no reason.

**Fix:** Make `dm_engine` a module-level singleton like `combat_engine`, `nav_engine`, etc.

### 2.3 LLM failure becomes the DM's voice
**Severity:** Medium — confusing UX on backend hiccups.

[`src/core/llm_client.py:48`](src/core/llm_client.py:48) returns the literal string `"Error: Failed to perform story generation."` on any LLM exception. That string is then displayed in the chat as if the DM said it.

**Fix:** Raise instead of returning the error string; let the route catch it and either retry or display a real error toast.

### 2.4 No proficiency bonus or weapon-specific attack bonus in combat
**Severity:** Low/Medium — combat feels samey at all levels.

Player attack bonus is just the STR modifier. There's no proficiency bonus (would scale with level) and no weapon-specific bonus. Level-ups give HP but not measurably better combat.

---

## 3. Gameplay Gaps (the biggest opportunity)

### 3.1 Combat has only two actions: Attack, Flee
This is the largest single gameplay improvement available. There's no:
- **Spell casting** (wizards/clerics/druids have no class identity in combat)
- **Item use** (potions exist nowhere — no healing, no buffs, no throwables)
- **Defensive actions** (Dodge, Disengage, Help)
- **Multi-target attacks** or **range** (everything is 1v1 melee assumed)

### 3.2 No structured NPC dialogue
NPCs are generated and have per-NPC MGL memory namespaces (great!), but there's no UI or endpoint to *talk* to an NPC specifically. The only NPC interaction is "combat or nothing." A `/api/npc/talk` endpoint scoped to a single NPC's personality + memory would unlock huge depth.

### 3.3 No quest tracking UI
[`src/generators/quest_gen.py`](src/generators/quest_gen.py) generates `quest_opportunity` nodes and stores them in Neo4j, but there's no panel listing active quests for the player. The Story Arcs panel shows the high-level narrative shape but not concrete objectives like "Smuggle flour past the guards."

### 3.4 No rest / HP recovery mechanic
HP is restored only on level-up. There's `/api/time/advance` but no integration with healing. A simple "Short Rest" (recover some HP, advance time 1h) and "Long Rest" (full HP, advance 8h) would close a critical loop.

### 3.5 Death has no consequence
[`src/api/routes.py:887`](src/api/routes.py:887) — on defeat, player HP is set to `1` and combat ends. Players can't actually die, which removes stakes.

**Suggestion:** D&D-style death saves (3 successes/failures), or a "scarring" system (defeat costs gold or an item).

### 3.6 Factions don't auto-react to player actions
You can attack a faction NPC and your reputation with that faction doesn't change. Combat and reputation are siloed. A simple hook in `_handle_combat_victory` to detect faction-affiliated enemies and apply rep delta would tie these systems together.

### 3.7 Story arcs are narrative-only
Advancing/resolving an arc has no mechanical reward (XP, gold, items, faction rep). Arcs are flavor text disconnected from progression.

### 3.8 No XP from non-combat
Skill-check successes track `skill_uses` and slowly raise stat modifiers, but there's no XP gain for clever roleplay, completed quests, or discoveries. Combat is the only XP source.

---

## 4. Performance & UX Rough Edges

### 4.1 DM response is blocking — no streaming
[`src/core/llm_client.py:50`](src/core/llm_client.py:50) has `generate_text_stream` but it's never used. Every player message waits 5-15s for the full response before anything appears. The user sees "The Dungeon Master is thinking..." the whole time.

**Fix:** Switch `/api/ask` to a streaming endpoint (FastAPI `StreamingResponse` or WebSocket); ChatPanel renders tokens as they arrive. This is the **single biggest perceived-speed improvement** available.

### 4.2 Each `/api/ask` makes 2-3 LLM calls
The pipeline does: intent reasoning (Mistral) → main response (LLaMA) → theme alignment check (Mistral, fire-and-forget). With slow LLMs, this compounds.

**Fix:** Make intent reasoning opt-in (already a flag, but defaulted true); drop theme check or batch it across N turns.

### 4.3 Polling-heavy frontend
Eight components poll on intervals (2.5s combat, 5s inventory, 8s journal/character, 10s travel/world, 15s map/reputation, etc.). On a busy game session, this is 20-50 HTTP requests/minute even when the player is just reading.

**Fix:** Expand the WebSocket (`/api/ws/state`) to broadcast state-change events; components subscribe instead of poll. The infrastructure is already there for notifications — extend it.

### 4.4 Hardcoded URL mix
Some files use `http://127.0.0.1:8000`, others `http://localhost:8000`. Works in dev but will trip CORS or hostname issues if your friend deploys it anywhere.

**Fix:** Single source of truth — `client/src/config.js` exports `API_URL`, all components import it.

### 4.5 Notification truncation
[`src/api/routes.py:163`](src/api/routes.py:163) — DM responses are truncated at 80 chars for the toast notification. Often you see mid-sentence cutoffs like "The orc raises his axe and bell…"

**Fix:** Truncate at sentence boundary, or don't push DM responses to toast at all (the chat already shows them).

### 4.6 No "saved" indicator
Actions persist to SQLite, but the player has no feedback that their state is safe. A subtle checkmark in the top-right that flashes "✓ Saved" on persistence events would give peace of mind.

### 4.7 No loading state on several buttons
- `CharacterCreator.jsx` "Forge Character" — there is loading state, good
- `WorldBuilder.jsx` "Initialize World" — has loading state, good
- `TravelPanel.jsx` — has loading state, good
- `ReputationPanel.jsx` +/- buttons — `busy[id]` is set but the button doesn't visually change

### 4.8 CardOverlay is dead code
Now that the "Debug: Reveal Item Card" button is removed, `CardOverlay` is never triggered. The `Image Generator Hook (ComfyUI)` placeholder inside it suggests this was meant for showing rare item drops in style.

**Recommendation:** Either wire it into loot drops on combat victory (show legendary items as cards), or delete it.

---

## 5. UX / First-Time Player Experience

Your friend is the target user. Imagine he opens the app for the first time:

- He sees the chat with one greeting message — no obvious next step.
- He doesn't know that the "Character" button creates a character (and that he needs one before combat works).
- He doesn't know what "Travel" or "Region danger level" means.
- He doesn't know that typing free-form actions like "I look around the tavern" is how you play.

### Highest-impact onboarding ideas
1. **First-run modal** — One-screen "Welcome! Here's how to play" with three steps: (1) Create your character (Character button), (2) Set up a world (World Setup), (3) Tell the DM what you do in the chat. Dismiss-and-don't-show-again.
2. **Suggested-action chips below the chat input** — Buttons like *"Look around"*, *"Check my surroundings"*, *"Approach the nearest person"*. Click → fills the input. Great training wheels for someone who's never played a TTRPG.
3. **Quick-start campaigns** — Pre-built scenarios in WorldBuilder ("The Goblin Skirmish", "Lost in the Mire") that seed a complete world + opening hook in one click.
4. **Help (`?`) tooltip on each panel** — One sentence explaining what the panel does.

---

## 6. Architecture Issues (low priority, mention only)

- **`src/web/`** dir from a previous prototype was flagged as dead in earlier audits but not deleted.
- **Inventory `equip_item`** silently replaces whatever is in the slot — no UI confirmation for valuable swaps.
- **MGL namespace `dnd_world_state`** must be manually created before first run (mentioned in MEMORY.md). Should be auto-created on server start.
- **No automated tests** — the engine has ~2000 lines of Python and no `tests/` directory.

---

## 7. Pitched Gameplay Improvements (ranked by leverage)

### Tier 1 — Biggest gameplay-feel wins

**A. Stream DM responses token-by-token**
Change `/api/ask` to use `StreamingResponse`. Chat shows the DM "writing" in real time. The same 12-second LLM call *feels* dramatically faster and more alive.
Effort: ~1 hour. Impact: massive.

**B. Wire equipped weapon → combat damage**
Add `damage_dice` to weapon items, read from equipped main_hand in combat. Suddenly "loot" matters.
Effort: ~1 hour. Impact: huge for progression feel.

**C. Combat actions: Attack / Cast / Use Item / Dodge**
Even three more buttons would transform combat. Start with:
- **Cast**: opens a spell list scoped to the character's class (Wizards get Fire Bolt, Magic Missile, Shield; Clerics get Cure Wounds, Sacred Flame; Fighters get Second Wind).
- **Use Item**: dropdown of consumables from inventory.
- **Dodge**: +AC until next turn.
Effort: half day. Impact: combat becomes engaging instead of clicking the same button.

**D. NPC dialogue panel**
When the player mentions an NPC by name in chat, the DM can flag that NPC is "responding directly." Show their portrait + name + a dialogue mini-panel where the player can ask multiple things in a focused turn. Behind the scenes, route to the NPC's per-NPC MGL namespace so they remember conversations.
Effort: 1 day. Impact: huge — turns NPCs from window dressing into characters.

### Tier 2 — Polish that compounds

**E. Suggested-actions chips below chat input**
3-5 context-aware buttons that fill the chat input. Generated by a tiny logic-LLM call after each DM response (`Given this DM message, suggest 4 short player actions`).
Effort: ~3 hours. Impact: huge for non-RPG players.

**F. Rest mechanic**
"Short Rest" (1h, +1d6 HP, advance time) and "Long Rest" (8h, full HP, advance time, trigger world simulation tick). Single endpoint, two buttons in the CharacterHUD.
Effort: ~1 hour. Impact: closes the survival loop.

**G. Quest Tracker panel**
List active `quest_opportunity` nodes from Neo4j. Each card: "Who" / "What" / "Why" with a "Complete" button (gives XP and gold). Story arcs already have UI; this complements them with concrete objectives.
Effort: ~2 hours. Impact: gives players a sense of direction.

**H. Faction-aware combat consequences**
On combat victory, check if the defeated enemy was affiliated with a faction (faction_id on monster). If so, apply rep delta to that faction. This makes attacking faction members matter.
Effort: ~30 min. Impact: ties two systems together cleanly.

### Tier 3 — Nice to have

**I. Sound effects on dice rolls and combat hits** (Web Audio API, no library needed).
**J. Critical hit / level-up CardOverlay** — repurpose the existing CardOverlay component.
**K. Auto-equip starting items** after character creation.
**L. Death saves** — 3 strikes mechanic on combat defeat instead of magic HP=1.
**M. Single API config file** — clean up the localhost/127.0.0.1 inconsistency.
**N. WebSocket-driven state** — replace polling.

---

## 8. Recommended Roadmap

If I were prioritizing for your friend's enjoyment:

| Week | Focus | Outcome |
|------|-------|---------|
| 1 | Tier 1A (streaming) + 1B (weapons→damage) + Critical 2.1/2.3 | DM feels alive, loot matters, errors stop showing as DM lines |
| 2 | Tier 1C (combat actions) + 1D (NPC dialogue) | Combat depth + meaningful NPCs |
| 3 | Tier 2E (suggested actions) + 2F (rest) + 2G (quest tracker) + onboarding modal | First-run experience is smooth, gameplay loop is complete |
| later | Tier 3 polish, performance | |

After week 3, your friend can sit down cold, hit the onboarding flow, create a character, accept a quest, fight goblins with his actual longsword, talk to the innkeeper for clues, and rest at the tavern. That's a real D&D session.

---

## 9. What's Already Great

Worth flagging because audits skew negative:

- The architecture is *clean* — engines, generators, routes are well separated.
- Per-NPC MGL namespaces is a sophisticated design choice that pays off in dialogue depth.
- The dual-LLM routing (LLaMA for story, Mistral for logic) is smart and saves time.
- The 3-act story arc structure with theme-drift checks is more thoughtful than most homebrew DMs do.
- The faction reputation + trade-modifier integration is exactly the right kind of system-tying-into-system you want more of (see 7H).
- The world-from-vault seeding lets a worldbuilder write Obsidian notes that become live game data — extremely cool.

The bones are great. The remaining work is mostly about making the gameplay loop *click* for a non-developer who just wants to play.
