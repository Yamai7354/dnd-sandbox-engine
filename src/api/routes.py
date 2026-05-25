import os
import random
import uuid
from typing import Optional
from pathlib import Path
from fastapi import FastAPI, APIRouter, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import asyncio
import json
import httpx

from core.vault import VaultManager
from core.llm_client import ModelRouter
from core.dm_engine import DungeonMaster
from core.database import init_db, add_chat_message, get_recent_history
from core.game_persistence import (
    load_inventory, load_trading, load_navigation, load_journal,
    save_inventory, save_player, save_journal,
    save_character, load_character, save_story_arcs, load_story_arcs,
    save_combat, load_combat,
    save_campaign_slot, load_campaign_slot, list_campaign_slots,
    save_session_notes, load_session_notes,
    save_foreshadowing_ledger, load_foreshadowing_ledger,
    save_world_intrusion, load_world_intrusion,
)
from core.combat.engine import CombatEngine as _CombatEngine
from core.npc_memory import create_npc_namespace, ingest_npc_exchange, retrieve_npc_memory
from core.reputation import (
    get_all_reputations, update_reputation, build_reputation_context, get_trade_modifier,
)
from core import interview as interview_engine
from core.interview import INTERVIEW_STEPS
from neo4j import GraphDatabase
from core.mechanics.dice import DiceEngine
from core.mechanics.navigation import NavigationEngine
from core.mechanics.inventory import InventoryEngine, InventoryItem
from core.mechanics.economy import TradingEngine
from core.mechanics.skill_checks import SkillCheckEngine
from core.mechanics.journal import JournalEngine
from core.world_state.manager import WorldStateManager
from core.world_state.factions import FactionManager
from core.world_state.metrics import MetricsAggregator
from core.world_state.time_sim import TimeSimulation
from core.world_state.query import WorldQueryAPI
from generators.character_gen import CharacterGenerator
from generators.story_gen import StoryGenerator
from generators.npc_gen import NPCGenerator, MonsterGenerator
from generators.faction_gen import FactionGenerator

app = FastAPI(title="D&D AI Assistant Engine", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Core singletons
vault = VaultManager(os.getenv("OBSIDIAN_VAULT_PATH", "e:\\ai\\dnd\\dnd_vault"))
llm_router = ModelRouter()
neo_driver = GraphDatabase.driver("neo4j://127.0.0.1:7687", auth=("neo4j", "memorygraphdev"))
db = init_db()
dice_engine = DiceEngine()

# World State (pass neo_driver so both use Cypher directly)
state_manager = WorldStateManager(neo_driver)
query_api = WorldQueryAPI(neo_driver)
faction_manager = FactionManager(query_api, state_manager)
metrics = MetricsAggregator(query_api)
time_sim = TimeSimulation(query_api, state_manager)

# Generators
char_gen = CharacterGenerator(vault, llm_router, state_manager)
story_gen = StoryGenerator(vault, llm_router, state_manager)
npc_gen = NPCGenerator(vault, llm_router, state_manager)
monster_gen = MonsterGenerator(vault, llm_router, state_manager)
faction_gen = FactionGenerator(vault, llm_router, state_manager, faction_manager)

# Persistent game mechanic engines (loaded from SQLite on startup)
inventory_engine = load_inventory(db)
trading_engine = load_trading(db)
nav_engine = load_navigation(db, monster_gen)
journal_engine = load_journal(db)
skill_engine = SkillCheckEngine()
combat_engine = _CombatEngine()

# Restore active story arcs from last session (BX-6)
story_gen.active_arcs = load_story_arcs(db)

router = APIRouter()

_MGL_URL = os.getenv("MGL_URL", "http://127.0.0.1:8080")
_MGL_NAMESPACE = "dnd_world_state"
_MGL_PROJECT = "dnd_game"
_MGL_SESSION = "game_session_main"
dm_engine = DungeonMaster(vault, llm_router, neo_driver=neo_driver, mgl_url=_MGL_URL)


async def _mgl_ingest_exchange(user_text: str, dm_text: str):
    """Fire-and-forget: ingest one DM exchange into MGL episodic memory then run the pipeline."""
    episode_id = str(uuid.uuid4())
    payload = {
        "namespace": _MGL_NAMESPACE,
        "project_id": _MGL_PROJECT,
        "session_id": _MGL_SESSION,
        "episode_id": episode_id,
        "messages": [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": dm_text},
        ],
        "importance": 0.7,
    }
    pipeline_payload = {
        "namespace": _MGL_NAMESPACE,
        "project_id": _MGL_PROJECT,
        "episode_id": episode_id,
        "reflect_first": True,
    }
    async with httpx.AsyncClient() as client:
        try:
            await client.post(f"{_MGL_URL}/ingest/chat", json=payload, timeout=10)
            await client.post(f"{_MGL_URL}/pipeline/episode", json=pipeline_payload, timeout=30)
        except Exception as e:
            print(f"MGL ingest failed (non-critical): {e}")


class AskRequest(BaseModel):
    question: str
    location_focus: str = "Locations" # e.g., 'Locations/Riverwood' to target RAG
    genre: str = ""  # campaign genre key, injected into DM context

class RollRequest(BaseModel):
    sides: int = 20
    modifier: int = 0

@app.post("/api/roll")
def roll_dice(req: RollRequest):
    return dice_engine.roll(sides=req.sides, modifier=req.modifier)

@app.post("/api/ask")
async def ask_dm(req: AskRequest):
    global _exchange_count
    add_chat_message(db, role="user", content=req.question)
    arc_context = story_gen.get_current_arc_context()
    history_records = get_recent_history(db)
    character = load_character(db)
    npc_context = await _build_npc_context(req.question)
    reputation_context = _build_rep_context()
    main_hand = inventory_engine.equipped.get("main_hand")
    weapon_name = main_hand.name if main_hand else None
    session_notes = load_session_notes(db)
    foreshadowing_ledger = load_foreshadowing_ledger(db)
    active_seeds = [s for s in foreshadowing_ledger if not s.get("resolved")]
    world_intrusion = load_world_intrusion(db)
    if world_intrusion:
        save_world_intrusion(db, "")

    try:
        answer = await dm_engine.generate_dm_response(
            player_input=req.question,
            location_focus=req.location_focus,
            history_records=history_records,
            use_reasoning=True,
            arc_context=arc_context,
            character=character,
            npc_context=npc_context,
            reputation_context=reputation_context,
            weapon_name=weapon_name,
            genre=req.genre,
            session_notes=session_notes,
            foreshadowing_seeds=active_seeds,
            world_intrusion=world_intrusion,
        )
    except Exception as e:
        print(f"DM generation error: {e}")
        asyncio.create_task(push_notification("⚠️ Error", "The Dungeon Master is unavailable. Please try again.", "warning"))
        return {"response": "The Dungeon Master pauses, momentarily lost in thought. Try again in a moment."}

    add_chat_message(db, role="dm", content=answer)
    asyncio.create_task(_mgl_ingest_exchange(req.question, answer))
    asyncio.create_task(push_notification("DM", answer[:80] + "…" if len(answer) > 80 else answer, "dm"))
    asyncio.create_task(_ingest_npc_exchanges(req.question, answer))
    asyncio.create_task(_update_session_notes(req.question, answer))
    asyncio.create_task(_update_foreshadowing_ledger(req.question, answer))
    _exchange_count += 1
    if _exchange_count % random.randint(3, 5) == 0:
        asyncio.create_task(_generate_world_intrusion())
    return {"response": answer}


@app.post("/api/ask/stream")
async def ask_dm_stream(req: AskRequest):
    add_chat_message(db, role="user", content=req.question)
    arc_context = story_gen.get_current_arc_context()
    history_records = get_recent_history(db)
    character = load_character(db)
    npc_context = await _build_npc_context(req.question)
    reputation_context = _build_rep_context()
    main_hand = inventory_engine.equipped.get("main_hand")
    weapon_name = main_hand.name if main_hand else None

    # Load continuity context (generated async from previous exchanges)
    session_notes = load_session_notes(db)
    foreshadowing_ledger = load_foreshadowing_ledger(db)
    active_seeds = [s for s in foreshadowing_ledger if not s.get("resolved")]
    world_intrusion = load_world_intrusion(db)
    if world_intrusion:
        save_world_intrusion(db, "")  # consume — used once per exchange

    async def event_stream():
        global _exchange_count
        collected: list[str] = []
        try:
            async for token in dm_engine.generate_dm_response_stream(
                player_input=req.question,
                location_focus=req.location_focus,
                history_records=history_records,
                use_reasoning=True,
                arc_context=arc_context,
                character=character,
                npc_context=npc_context,
                reputation_context=reputation_context,
                weapon_name=weapon_name,
                genre=req.genre,
                session_notes=session_notes,
                foreshadowing_seeds=active_seeds,
                world_intrusion=world_intrusion,
            ):
                collected.append(token)
                yield f"data: {json.dumps({'token': token})}\n\n"
        except Exception as e:
            print(f"DM stream error: {e}")
            yield f"data: {json.dumps({'error': True})}\n\n"
            return

        answer = "".join(collected)
        suggestions: list[str] = []
        if answer:
            add_chat_message(db, role="dm", content=answer)
            asyncio.create_task(_mgl_ingest_exchange(req.question, answer))
            asyncio.create_task(push_notification("DM", answer[:80] + "…" if len(answer) > 80 else answer, "dm"))
            asyncio.create_task(_ingest_npc_exchanges(req.question, answer))
            if arc_context:
                asyncio.create_task(dm_engine._check_theme_alignment(answer, arc_context))
            # Continuity systems — run async, ready for next exchange
            asyncio.create_task(_update_session_notes(req.question, answer))
            asyncio.create_task(_update_foreshadowing_ledger(req.question, answer))
            _exchange_count += 1
            if _exchange_count % random.randint(3, 5) == 0:
                asyncio.create_task(_generate_world_intrusion())
            try:
                sug_prompt = (
                    f"The Dungeon Master just said:\n{answer[-500:]}\n\n"
                    "Give exactly 3 short player actions (6 words max each) that make sense right now. "
                    'Return ONLY a valid JSON array, e.g. ["Examine the lock", "Ask the guard", "Draw your sword"]'
                )
                raw = await llm_router.generate_text(
                    sug_prompt, task_type="intent",
                    system_prompt="You generate player action suggestions. Return a JSON array of 3 short actions only."
                )
                clean = raw.strip().replace("```json", "").replace("```", "").strip()
                parsed = json.loads(clean)
                if isinstance(parsed, list):
                    suggestions = [str(s) for s in parsed[:3]]
            except Exception:
                pass

        yield f"data: {json.dumps({'done': True, 'suggestions': suggestions})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@app.get("/api/state")
def get_state():
    return {
        "state": "Running",
        "currentLocation": nav_engine.player_location,
        "gold": trading_engine.player_gold,
    }

@app.get("/api/dm/world_view")
async def get_world_view():
    """CO-50: Structured State Export for DM agents and WorldStatus UI."""
    quests_nodes = await query_api.get_entities_by_type("quest_opportunity")
    quests = [q.get("properties") for q in quests_nodes] if quests_nodes else []

    factions_nodes = await query_api.get_entities_by_type("faction")
    factions = [f.get("properties") for f in factions_nodes] if factions_nodes else []

    # Derive tension from factions with high aggression
    high_tension = [f for f in factions if f.get("aggression_level", 50) > 70]
    global_tension = min(100, 40 + len(high_tension) * 15)

    return {
        "active_quests": quests,
        "factions_status": factions,
        "tensions": {"High Tension Zones": high_tension},
        "global_tension": global_tension,
    }


# ==========================================
# Phase 6B: Depth & Systems Endpoints
# ==========================================

# --- GP-B1/B2/B3: Navigation & Movement ---

class MoveRequest(BaseModel):
    destination: str
    destination_type: str = "settlement"
    origin_type: str = "settlement"
    region_tension: int = 50

@app.post("/api/move")
async def move_player(req: MoveRequest):
    result = await nav_engine.move_to(
        req.destination, req.destination_type, req.origin_type, req.region_tension
    )
    journal_engine.add_entry(
        category="event",
        title=f"Traveled to {req.destination}",
        content=f"Arrived after {result['travel_hours']}h. Encounter: {result['encounter_triggered']}",
        tags=["travel"],
    )
    save_player(db, trading_engine.player_gold, nav_engine.player_location)
    save_journal(db, journal_engine)

    # CB-10: Auto-start combat when a creature encounter triggers during travel
    encounter = result.get("encounter")
    if encounter and encounter.get("creature"):
        character = load_character(db)
        if character:
            creature = encounter["creature"]
            is_boss = req.region_tension > 80 and encounter.get("is_critical", False)  # CB-11
            boss_idx = 0 if is_boss else None
            combat_state = combat_engine.start_combat([creature], character, boss_index=boss_idx)
            save_combat(db, combat_state)
            result["combat_started"] = True
            result["combat_id"] = combat_state["combat_id"]
            asyncio.create_task(push_notification(
                "⚔️ Ambush!" if is_boss else "⚔️ Encounter!",
                f"{'Boss: ' if is_boss else ''}{creature['name']} appears!",
                "warning",
            ))

    return result

@app.get("/api/location")
def get_location():
    return {"current_location": nav_engine.player_location}

# --- GP-B10/B11/B12: Inventory ---

class AddItemRequest(BaseModel):
    id: str
    name: str
    item_category: str = "utility"
    weight: float = 1.0
    rarity: str = "Common"
    stat_modifiers: dict = {}

class EquipRequest(BaseModel):
    item_id: str
    slot: str

@app.get("/api/inventory")
def get_inventory():
    return inventory_engine.get_inventory()

@app.post("/api/inventory/add")
def add_to_inventory(req: AddItemRequest):
    item = InventoryItem(
        id=req.id, name=req.name, item_category=req.item_category,
        weight=req.weight, rarity=req.rarity, stat_modifiers=req.stat_modifiers,
    )
    result = inventory_engine.add_item(item)
    if result["success"]:
        journal_engine.add_entry("event", f"Acquired: {req.name}", f"Added {req.rarity} {req.item_category} to inventory.", ["item_acquired"])
        save_inventory(db, inventory_engine)
        save_journal(db, journal_engine)
    return result

@app.post("/api/inventory/remove")
def remove_from_inventory(item_id: str):
    result = inventory_engine.remove_item(item_id)
    if result.get("success"):
        save_inventory(db, inventory_engine)
    return result

@app.post("/api/inventory/equip")
def equip_item(req: EquipRequest):
    result = inventory_engine.equip_item(req.item_id, req.slot)
    if result.get("success"):
        save_inventory(db, inventory_engine)
    return result

@app.post("/api/inventory/unequip")
def unequip_item(item_id: str):
    result = inventory_engine.unequip_item(item_id)
    if result.get("success"):
        save_inventory(db, inventory_engine)
    return result

@app.get("/api/inventory/modifiers")
def get_active_modifiers():
    return inventory_engine.get_active_modifiers()

# --- GP-B20/B21: Economy ---

class TradeRequest(BaseModel):
    item_id: str
    item_name: str
    item_category: str = "utility"
    weight: float = 1.0
    rarity: str = "Common"
    price: int = 10

@app.post("/api/trade/buy")
def buy_item(req: TradeRequest):
    item = InventoryItem(id=req.item_id, name=req.item_name, item_category=req.item_category, weight=req.weight, rarity=req.rarity)
    # RP-2: Apply reputation-based price modifier
    trade_mod = get_trade_modifier(get_all_reputations(neo_driver))
    adjusted_price = max(1, round(req.price * trade_mod))
    buy_result = trading_engine.buy_item(item, adjusted_price)
    if buy_result["success"]:
        inventory_engine.add_item(item)
        save_inventory(db, inventory_engine)
        save_player(db, trading_engine.player_gold, nav_engine.player_location)
    buy_result["reputation_modifier"] = trade_mod
    return buy_result

@app.post("/api/trade/sell")
def sell_item(item_id: str):
    target = inventory_engine._find_item(item_id)
    if not target:
        return {"success": False, "reason": "Item not in inventory"}
    # RP-2: Hostile factions reduce sell price (supply looks artificially high)
    trade_mod = get_trade_modifier(get_all_reputations(neo_driver))
    sell_result = trading_engine.sell_item(target, region_demand=1.0 / trade_mod)
    if sell_result["success"]:
        inventory_engine.remove_item(item_id)
        save_inventory(db, inventory_engine)
        save_player(db, trading_engine.player_gold, nav_engine.player_location)
    return sell_result

@app.get("/api/trade/gold")
def get_gold():
    return {"gold": trading_engine.player_gold}

# --- GP-B30/B31: Skill Checks ---

class SkillCheckRequest(BaseModel):
    stat_modifier: int = 0
    difficulty: int = 12
    advantage: bool = False
    disadvantage: bool = False
    skill_name: str = ""  # PG-3: optional skill name for progression tracking

@app.post("/api/skill_check")
def skill_check(req: SkillCheckRequest):
    result = skill_engine.check(req.stat_modifier, req.difficulty, req.advantage, req.disadvantage)
    # PG-3: Track skill uses on active character
    if req.skill_name:
        character = load_character(db)
        if character:
            new_mod = combat_engine.track_skill_use(character, req.skill_name, result.get("passed", False))
            if new_mod is not None:
                save_character(db, character)
                result["skill_improved"] = True
                result["new_modifier"] = new_mod
    return result

# --- GP-B40/B41: Journal ---

class JournalEntryRequest(BaseModel):
    category: str = "event"
    title: str
    content: str
    tags: list = []

class DecisionRequest(BaseModel):
    situation: str
    choice_made: str
    alternatives: list = []

@app.get("/api/journal")
def get_journal(category: str = None, limit: int = 20):
    return journal_engine.get_entries(category=category, limit=limit)

@app.post("/api/journal/add")
def add_journal_entry(req: JournalEntryRequest):
    result = journal_engine.add_entry(req.category, req.title, req.content, req.tags)
    save_journal(db, journal_engine)
    return result

@app.post("/api/journal/decision")
def record_decision(req: DecisionRequest):
    result = journal_engine.record_decision(req.situation, req.choice_made, req.alternatives)
    save_journal(db, journal_engine)
    return result

@app.get("/api/journal/decisions")
def get_decisions(limit: int = 10):
    return journal_engine.get_decisions(limit=limit)


# ==========================================
# Phase 7: Procedural Generator Endpoints
# ==========================================

# --- GEN-1: Character ---
class CharacterGenRequest(BaseModel):
    race: str = "Human"
    character_class: str = "Fighter"
    level: int = 1
    origin_context: str = ""

@app.post("/api/generate/character")
async def generate_character_endpoint(req: CharacterGenRequest):
    return await char_gen.generate_character(
        race=req.race,
        character_class=req.character_class,
        level=req.level,
        origin_context=req.origin_context
    )

# --- GEN-2: Story ---
class StoryArcGenRequest(BaseModel):
    world_context: str = ""
    faction_goals: str = ""
    tension_level: int = 50
    player_decisions: str = ""

@app.post("/api/generate/story_arc")
async def generate_story_arc_endpoint(req: StoryArcGenRequest):
    arc = await story_gen.generate_arc(
        world_context=req.world_context,
        faction_goals=req.faction_goals,
        tension_level=req.tension_level,
        player_decisions=req.player_decisions,
    )
    if arc:
        save_story_arcs(db, story_gen.active_arcs)
    return arc

@app.get("/api/story/active")
def get_active_story_arcs_endpoint():
    return story_gen.get_active_arcs()

# --- GEN-3: NPC & Monster ---
class NPCGenRequest(BaseModel):
    location: str
    occupation: str = "Commoner"
    tension_level: int = 50

@app.post("/api/generate/npc")
async def generate_npc_endpoint(req: NPCGenRequest):
    return await npc_gen.generate_npc(
        location=req.location,
        occupation=req.occupation,
        tension_level=req.tension_level
    )

class MonsterGenRequest(BaseModel):
    region: str
    difficulty_tier: str = "Medium"
    encounter_type: str = "wild_creature"
    player_level: int = 1

@app.post("/api/generate/monster")
async def generate_monster_endpoint(req: MonsterGenRequest):
    return await monster_gen.generate_monster(
        region=req.region,
        difficulty_tier=req.difficulty_tier,
        encounter_type=req.encounter_type,
        player_level=req.player_level
    )

# --- GEN-4: Faction ---
class FactionGenRequest(BaseModel):
    region: str
    guild_type: str = "merchant"
    ideological_seed: str = ""

@app.post("/api/generate/faction")
async def generate_faction_endpoint(req: FactionGenRequest):
    return await faction_gen.generate_faction(
        region=req.region,
        guild_type=req.guild_type,
        ideological_seed=req.ideological_seed
    )


# ==========================================
# World Simulation Control Endpoints
# ==========================================

class TimeAdvanceRequest(BaseModel):
    days: int = 1

@app.post("/api/time/advance")
async def advance_time(req: TimeAdvanceRequest):
    """CO-40: Advance world time and run faction/tension simulation tick."""
    new_tick = await time_sim.increment_time(days=req.days)
    return {"new_tick": new_tick, "days_advanced": req.days}

@app.get("/api/time/current")
async def get_current_time():
    tick = await time_sim.get_current_time()
    return {"global_tick": tick}

@app.get("/api/world/stability")
async def get_world_stability():
    """WS-40: Get the current global stability index."""
    score = await metrics.update_global_stability()
    return {"global_stability": score}

class ChaosRequest(BaseModel):
    chaos_modifier: float  # 0.5 = calmer, 1.0 = default, 2.0 = very chaotic

@app.post("/api/world/chaos")
def set_chaos(req: ChaosRequest):
    """CO-71: Adjust the chaos vs stability slider."""
    clamped = max(0.1, min(5.0, req.chaos_modifier))
    state_manager.tuning["chaos_modifier"] = clamped
    return {"chaos_modifier": clamped}

@app.get("/api/world/chaos")
def get_chaos():
    return state_manager.tuning


# ==========================================
# Character Interview Engine (Phase 7 CG-1/2/3)
# ==========================================

@app.post("/api/interview/start")
def interview_start():
    """CG-1: Begin a guided character creation session."""
    return interview_engine.start_session()

class InterviewAnswerRequest(BaseModel):
    session_id: str
    answer: str

@app.post("/api/interview/answer")
async def interview_answer(req: InterviewAnswerRequest):
    """CG-2/CG-3: Submit an answer and receive the next question (or final character)."""
    result = await interview_engine.process_answer(req.session_id, req.answer, llm_router)

    if result.get("complete") and result.get("character"):
        character = result["character"]
        # IX-1: Persist character to SQLite
        save_character(db, character)
        # IX-3: Auto-forge starting items into inventory
        asyncio.create_task(_forge_starting_items(character))
        asyncio.create_task(push_notification(
            "Character Created",
            f"{character.get('name', 'Your hero')} is ready for adventure!",
            "success"
        ))

    return result

@app.get("/api/interview/status/{session_id}")
def interview_status(session_id: str):
    """Return the current state of an interview session."""
    session = interview_engine.get_session(session_id)
    if not session:
        return {"error": "Session not found"}
    return {
        "session_id": session_id,
        "step": INTERVIEW_STEPS[session["step_index"]] if not session["complete"] else "complete",
        "complete": session["complete"],
        "answers_so_far": list(session["answers"].keys()),
    }


# ==========================================
# Location Generator
# ==========================================

from generators.map_gen import MapGenerator as _MapGen
_map_gen = _MapGen(vault, llm_router)

class LocationGenRequest(BaseModel):
    name: str
    location_type: str = "Settlement"

@app.post("/api/generate/location")
async def generate_location(req: LocationGenRequest):
    path = await _map_gen.generate_location(req.name, req.location_type)
    return {"vault_path": path, "name": req.name, "type": req.location_type}


# ==========================================
# Character Endpoints (IX-1)
# ==========================================

@app.get("/api/character")
def get_character():
    character = load_character(db)
    if not character:
        return {"character": None}
    return {"character": character}

@app.delete("/api/character")
def delete_character():
    save_character(db, None)
    return {"status": "cleared"}


# ==========================================
# Story Arc Controls (IX-30)
# ==========================================

@app.post("/api/story/advance/{arc_id}")
async def advance_story_arc(arc_id: str):
    result = await story_gen.advance_arc(arc_id)
    if result:
        save_story_arcs(db, story_gen.active_arcs)
        asyncio.create_task(push_notification("Story", f"Arc advanced to Act {result['new_act']}", "info"))
    return result or {"error": "Arc not found"}

@app.post("/api/story/resolve/{arc_id}")
async def resolve_story_arc(arc_id: str):
    result = await story_gen.resolve_arc(arc_id)
    if result:
        save_story_arcs(db, story_gen.active_arcs)
        asyncio.create_task(push_notification("Arc Resolved", result.get("title", "Story arc complete"), "success"))
    return result or {"error": "Arc not found"}

@app.post("/api/story/generate")
async def generate_story_arc_from_world():
    """Convenience endpoint: seeds a new arc from live world state."""
    world_ctx = await query_api.build_llm_context()
    factions = await query_api.get_entities_by_type("faction")
    faction_goals = "; ".join([f.get("properties", {}).get("primary_goal", "") for f in factions[:3]])
    arc = await story_gen.generate_arc(world_context=world_ctx, faction_goals=faction_goals, tension_level=60)
    if arc:
        save_story_arcs(db, story_gen.active_arcs)
        asyncio.create_task(push_notification("New Arc", f"'{arc['name']}' has begun", "info"))
    return arc or {"error": "Generation failed"}


# ==========================================
# Map Markers (IX-10)
# ==========================================

_LOCATION_TYPE_COLORS = {
    "Settlement": "var(--accent-blue)",
    "Dungeon": "var(--accent-red)",
    "Ruins": "#f59e0b",
    "Forest": "#22c55e",
    "default": "var(--accent-purple)",
}

@app.get("/api/map/markers")
def get_map_markers():
    """IX-10: Return all known locations with map coordinates from Neo4j."""
    rows = state_manager._run_cypher(
        "MATCH (n) WHERE n.map_x IS NOT NULL AND n.map_y IS NOT NULL "
        "RETURN n.id AS id, n.name AS name, n.map_x AS x, n.map_y AS y, n.entity_type AS type LIMIT 50"
    )
    markers = [
        {
            "id": r["id"],
            "name": r["name"],
            "x": r["x"],
            "y": r["y"],
            "color": _LOCATION_TYPE_COLORS.get(r.get("type", ""), _LOCATION_TYPE_COLORS["default"]),
        }
        for r in rows if r.get("name")
    ]
    # Always include player position
    markers.append({
        "id": "player",
        "name": f"You ({nav_engine.player_location})",
        "x": 50,
        "y": 50,
        "color": "#ffffff",
        "is_player": True,
    })
    return {"markers": markers, "player_location": nav_engine.player_location}


# ==========================================
# WebSocket + Notification System (IX-20)
# ==========================================

clients: list = []


async def push_notification(title: str, message: str, type: str = "info"):
    """IX-20: Broadcast a toast notification to all connected WebSocket clients."""
    await broadcast_state({"notification": {"title": title, "message": message, "type": type}})


async def _forge_starting_items(character: dict):
    """IX-3: Auto-forge 2-3 class-appropriate starting items into inventory."""
    from generators.item_gen import ItemGenerator
    generator = ItemGenerator(state_manager)
    char_class = character.get("character_class", "Fighter")
    equipment_hints = character.get("starting_equipment", [])

    class_categories = {
        "Fighter": [("weapon", "martial"), ("armor", "heavy")],
        "Paladin": [("weapon", "holy"), ("armor", "heavy")],
        "Barbarian": [("weapon", "great"), ("armor", "light")],
        "Ranger": [("weapon", "ranged"), ("utility", "survival")],
        "Rogue": [("weapon", "light"), ("utility", "thieving tools")],
        "Wizard": [("weapon", "staff"), ("utility", "spellbook")],
        "Sorcerer": [("utility", "arcane focus"), ("weapon", "dagger")],
        "Warlock": [("utility", "eldritch focus"), ("weapon", "dagger")],
        "Cleric": [("weapon", "mace"), ("armor", "medium")],
        "Druid": [("weapon", "staff"), ("utility", "herbalism kit")],
        "Bard": [("weapon", "rapier"), ("utility", "musical instrument")],
        "Monk": [("weapon", "unarmed"), ("utility", "meditation beads")],
    }

    items_to_forge = class_categories.get(char_class, [("weapon", "basic"), ("utility", "pack")])
    hint_str = ", ".join(equipment_hints) if equipment_hints else char_class

    for category, context_hint in items_to_forge[:2]:
        try:
            item_id = await generator.generate_item(
                category=category,
                origin_context=f"{char_class} starting gear — {context_hint} (from: {hint_str})",
            )
            if item_id:
                rows = state_manager._run_cypher(
                    "MATCH (n {id: $id}) RETURN properties(n) AS props", id=item_id
                )
                if rows:
                    props = rows[0]["props"]
                    item = InventoryItem(
                        id=item_id,
                        name=props.get("name", "Unknown Item"),
                        item_category=category,
                        weight=props.get("weight", 1.0),
                        rarity=props.get("rarity", "Common"),
                    )
                    inventory_engine.add_item(item)
            save_inventory(db, inventory_engine)
        except Exception as e:
            print(f"Starting item forge failed: {e}")


@app.websocket("/api/ws/state")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    clients.append(websocket)
    # Push current state immediately on connect
    character = load_character(db)
    await websocket.send_text(json.dumps({
        "currentLocation": nav_engine.player_location,
        "gold": trading_engine.player_gold,
        "characterName": character.get("name") if character else None,
    }))
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        clients.remove(websocket)


async def broadcast_state(state_dict: dict):
    dead = []
    message = json.dumps(state_dict)
    for client in clients:
        try:
            await client.send_text(message)
        except Exception:
            dead.append(client)
    for c in dead:
        clients.remove(c)


# ==========================================
# Phase 10: Combat System (CB-1/2/3/4/5)
# ==========================================

class CombatStartRequest(BaseModel):
    enemies: list = []
    enemy_region: str = ""
    difficulty: str = "Medium"
    is_boss: bool = False

class CombatAttackRequest(BaseModel):
    target_id: str
    weapon_damage_sides: Optional[int] = None


@app.post("/api/combat/start")
async def start_combat(req: CombatStartRequest):
    character = load_character(db)
    if not character:
        return {"error": "No active character. Complete character creation first."}

    enemies = req.enemies
    if not enemies:
        monster = await monster_gen.generate_monster(
            region=req.enemy_region or nav_engine.player_location,
            difficulty_tier=req.difficulty,
        )
        if not monster:
            return {"error": "Monster generation failed"}
        enemies = [monster]

    boss_idx = 0 if req.is_boss else None
    main_hand = inventory_engine.equipped.get("main_hand")
    equipped_weapon = main_hand.model_dump() if main_hand else None
    state = combat_engine.start_combat(enemies, character, boss_index=boss_idx, equipped_weapon=equipped_weapon)
    save_combat(db, state)
    asyncio.create_task(push_notification(
        "⚔️ Boss Encounter!" if req.is_boss else "⚔️ Combat!",
        f"Facing {enemies[0].get('name', 'unknown')}",
        "warning",
    ))
    return state


async def _resolve_enemy_turns(state: dict) -> dict:
    """CB-4: Auto-resolve all consecutive enemy turns after the player acts."""
    while state.get("status") == "active" and state["current_turn"] != "player":
        enemy_id = state["current_turn"]
        enemy = state["participants"].get(enemy_id, {})
        if enemy.get("hp", 0) <= 0:
            combat_engine.advance_turn(state)
            continue

        # Generate a 1-sentence narrative description via Mistral (logic router)
        try:
            action_desc = await llm_router.generate_text(
                f"In one sentence, describe how {enemy['name']} attacks the player in a D&D battle.",
                task_type="logic",
            )
        except Exception:
            action_desc = f"{enemy['name']} strikes!"

        state["log"].append(f"🐉 {action_desc}")
        combat_engine.resolve_attack(enemy_id, "player", state)

        end = combat_engine.check_combat_end(state)
        if end:
            state["_end_condition"] = end
            return state

        combat_engine.advance_turn(state)

    return state


async def _handle_combat_victory(state: dict) -> dict:
    """CB-5 victory: award XP, roll loot, clear combat state."""
    state["status"] = "victory"
    xp_earned = combat_engine.compute_xp_reward(state)
    character = load_character(db)
    loot_drops = [
        p.get("loot_description", "")
        for pid, p in state["participants"].items()
        if pid != "player" and p.get("loot_description")
    ]

    xp_result = {}
    if character:
        xp_result = combat_engine.award_xp(character, xp_earned)
        save_character(db, character)
        journal_engine.add_entry(
            "combat", "Victory!",
            f"Defeated enemies. Gained {xp_earned} XP. Total: {character['xp']}",
            ["combat", "xp"],
        )
        save_journal(db, journal_engine)
        if xp_result.get("level_up"):
            lu = xp_result["level_up"]
            asyncio.create_task(push_notification(
                "🎉 Level Up!",
                f"You reached level {lu['new_level']}! +{lu['hp_gain']} HP",
                "success",
            ))
        else:
            asyncio.create_task(push_notification("Victory!", f"Gained {xp_earned} XP", "success"))

    save_combat(db, None)
    return {"status": "victory", "xp_earned": xp_earned, "xp_result": xp_result, "loot": loot_drops, "log": state["log"]}


async def _handle_combat_defeat(state: dict) -> dict:
    """CB-5 defeat: set player HP to 1 (narrative continuity), clear combat."""
    state["status"] = "defeat"
    character = load_character(db)
    if character:
        character["hp"] = 1
        save_character(db, character)
    journal_engine.add_entry("combat", "Defeat", "Fell in battle but survived by fortune.", ["combat"])
    save_journal(db, journal_engine)
    save_combat(db, None)
    asyncio.create_task(push_notification("💀 Defeat", "You barely escaped with your life.", "warning"))
    return {"status": "defeat", "log": state["log"]}


@app.post("/api/combat/attack")
async def combat_attack(req: CombatAttackRequest):
    state = load_combat(db)
    if not state or state.get("status") != "active":
        return {"error": "No active combat"}
    if state["current_turn"] != "player":
        return {"error": "Not player's turn", "current_turn": state["current_turn"]}

    attack_result = combat_engine.resolve_attack("player", req.target_id, state, req.weapon_damage_sides)
    if attack_result.get("error"):
        return attack_result

    end = combat_engine.check_combat_end(state)
    if end == "victory":
        return await _handle_combat_victory(state)
    if end == "defeat":
        return await _handle_combat_defeat(state)

    # Advance to enemy turns and resolve them
    combat_engine.advance_turn(state)
    state = await _resolve_enemy_turns(state)

    end = combat_engine.check_combat_end(state)
    if end == "victory":
        return await _handle_combat_victory(state)
    if end == "defeat":
        return await _handle_combat_defeat(state)

    save_combat(db, state)
    return {"attack": attack_result, "state": state}


@app.post("/api/combat/flee")
async def combat_flee():
    state = load_combat(db)
    if not state or state.get("status") != "active":
        return {"error": "No active combat"}

    flee_roll = random.randint(1, 20)
    if flee_roll >= 10:
        save_combat(db, None)
        asyncio.create_task(push_notification("Fled!", "You escaped the encounter.", "info"))
        return {"fled": True, "roll": flee_roll}

    # Failed flee — enemy gets a free attack
    state["log"].append(f"🏃 Flee failed (rolled {flee_roll})! Enemy strikes!")
    live_enemies = [pid for pid, p in state["participants"].items() if pid != "player" and p.get("hp", 0) > 0]
    if live_enemies:
        combat_engine.resolve_attack(random.choice(live_enemies), "player", state)
    end = combat_engine.check_combat_end(state)
    if end == "defeat":
        return await _handle_combat_defeat(state)
    save_combat(db, state)
    return {"fled": False, "roll": flee_roll, "state": state}


@app.get("/api/combat/state")
def get_combat_state():
    state = load_combat(db)
    return state or {"status": "none"}


# ==========================================
# Phase 10: XP & Leveling (PG-1/2)
# ==========================================

class AwardXPRequest(BaseModel):
    xp: int
    reason: str = ""

@app.post("/api/character/award_xp")
async def award_xp_endpoint(req: AwardXPRequest):
    character = load_character(db)
    if not character:
        return {"error": "No active character"}
    result = combat_engine.award_xp(character, req.xp)
    save_character(db, character)
    journal_engine.add_entry(
        "event", f"Gained {req.xp} XP",
        f"{req.reason or 'Experience gained'}. Total: {character['xp']} XP",
        ["xp"],
    )
    save_journal(db, journal_engine)
    if result.get("level_up"):
        lu = result["level_up"]
        asyncio.create_task(push_notification(
            "🎉 Level Up!", f"You reached level {lu['new_level']}! +{lu['hp_gain']} HP", "success"
        ))
        # PG-2: DM narrates the level-up moment
        asyncio.create_task(_narrate_level_up(character, lu["new_level"]))
    return result


async def _narrate_level_up(character: dict, new_level: int):
    """PG-2: Have the DM narrate a brief level-up moment and push it as a notification."""
    try:
        narration = await llm_router.generate_text(
            f"Write one dramatic sentence narrating that {character.get('name', 'the hero')}, "
            f"a level {new_level - 1} {character.get('character_class', 'adventurer')}, "
            f"just leveled up to level {new_level}.",
            task_type="story",
        )
        asyncio.create_task(push_notification("Level Up!", narration[:100], "success"))
    except Exception:
        pass


# ==========================================
# DM Continuity Systems
# ==========================================

async def _update_session_notes(player_text: str, dm_text: str) -> None:
    """After each exchange, rewrite the DM's living session notes via fast LLM."""
    existing = load_session_notes(db) or "(first scene — no notes yet)"
    prompt = (
        "You are the Dungeon Master refreshing your session notes after a scene.\n\n"
        f"CURRENT NOTES:\n{existing}\n\n"
        f"WHAT JUST HAPPENED:\nPlayer: {player_text}\nYou responded: {dm_text[:700]}\n\n"
        "Rewrite your notes. 250 words max. Use these exact sections:\n"
        "NPCS IN PLAY: [name — one defining trait — one thing they haven't said aloud]\n"
        "LIVE THREADS: [2-4 unresolved hooks, tensions, or promises you've established]\n"
        "WORLD BACKGROUND: [one thing happening offscreen the player hasn't noticed]\n"
        "SESSION REGISTER: [one word — the emotional tone so far]\n\n"
        "Keep what still matters. Add what's new. Drop what's resolved. Notes only, no preamble."
    )
    try:
        notes = await llm_router.generate_text(
            prompt, task_type="memory",
            system_prompt="You are a DM writing concise, specific session notes. No generic observations."
        )
        save_session_notes(db, notes.strip())
    except Exception as e:
        print(f"Session notes update failed: {e}")


async def _update_foreshadowing_ledger(player_text: str, dm_text: str) -> None:
    """Extract newly planted seeds and mark resolved ones in the foreshadowing ledger."""
    ledger = load_foreshadowing_ledger(db)
    active = [s for s in ledger if not s.get("resolved")]
    active_str = "\n".join(f"- {s['description']}" for s in active) or "(none yet)"
    prompt = (
        f"ACTIVE UNRESOLVED SEEDS:\n{active_str}\n\n"
        f"Player: {player_text}\nDM: {dm_text[:600]}\n\n"
        "Return JSON only — no commentary:\n"
        '{"newly_planted": ["specific narrative hook planted in this DM response (max 2, concrete and named)"], '
        '"resolved_descriptions": ["exact text of any active seed that just paid off"]}\n\n'
        "Seeds must be specific: a named person hinted at obliquely, a locked door, a recurring symbol, "
        "a threat named but not explained, a promise, a secret implied. Never extract vague atmosphere."
    )
    try:
        raw = await llm_router.generate_text(
            prompt, task_type="intent",
            system_prompt="Extract D&D narrative seeds. Return JSON only."
        )
        clean = raw.strip().replace("```json", "").replace("```", "").strip()
        result = json.loads(clean)
        for seed in ledger:
            for rd in result.get("resolved_descriptions", []):
                if rd.lower() in seed["description"].lower() or seed["description"].lower() in rd.lower():
                    seed["resolved"] = True
        for desc in result.get("newly_planted", []):
            if desc.strip():
                ledger.append({"id": str(uuid.uuid4())[:8], "description": desc.strip(), "resolved": False})
        save_foreshadowing_ledger(db, ledger[-50:])
    except Exception as e:
        print(f"Foreshadowing ledger update failed: {e}")


async def _generate_world_intrusion() -> None:
    """Generate an ambient world event to be woven into the next DM response."""
    try:
        factions = await query_api.get_entities_by_type("faction")
        faction_info = "; ".join(
            f"{f.get('properties',{}).get('name','?')} (aggression: {f.get('properties',{}).get('aggression_level',50)})"
            for f in factions[:3]
        ) if factions else "shifting political tensions"
    except Exception:
        faction_info = "shifting political tensions"

    prompt = (
        f"World faction state: {faction_info}\n\n"
        "Generate ONE ambient world event — a specific, observable detail bleeding into the current scene. "
        "1-2 sentences. Concrete and named. Not vague portent.\n\n"
        "Good: 'Three riders from the eastern garrison passed through at dawn. They didn't stop to eat.'\n"
        "Good: 'The tanners' guild shuttered half their stalls this morning. Word is they're waiting on something.'\n"
        "Bad: 'Something dark stirs in the east.' (too vague)\n\n"
        "World event:"
    )
    try:
        event = await llm_router.generate_text(
            prompt, task_type="memory",
            system_prompt="One specific ambient world event, 1-2 sentences, named and concrete."
        )
        save_world_intrusion(db, event.strip())
    except Exception as e:
        print(f"World intrusion generation failed: {e}")


_exchange_count = 0


# ==========================================
# NM-2/3 helpers — called from /api/ask
# ==========================================

async def _build_npc_context(player_input: str) -> str:
    """NM-3: Find NPC names in player input, retrieve their memory snippets."""
    try:
        rows = state_manager._run_cypher(
            "MATCH (n {entity_type: 'npc'}) RETURN n.id AS id, n.name AS name LIMIT 100"
        )
        snippets = []
        for row in rows:
            name = row.get("name", "")
            npc_id = row.get("id", "")
            if name and name.lower() in player_input.lower():
                memories = await retrieve_npc_memory(npc_id, player_input, _MGL_URL, limit=2)
                for m in memories:
                    snippets.append(f"[{name}] {m}")
        return "\n".join(snippets[:6]) if snippets else ""
    except Exception:
        return ""


async def _ingest_npc_exchanges(player_text: str, dm_text: str) -> None:
    """NM-2: Store exchange into any NPC namespace whose name appears in the response."""
    try:
        rows = state_manager._run_cypher(
            "MATCH (n {entity_type: 'npc'}) RETURN n.id AS id, n.name AS name LIMIT 100"
        )
        combined = (player_text + " " + dm_text).lower()
        for row in rows:
            name = row.get("name", "")
            npc_id = row.get("id", "")
            if name and name.lower() in combined:
                await ingest_npc_exchange(npc_id, player_text, dm_text, _MGL_URL)
    except Exception:
        pass


def _build_rep_context() -> str:
    """RP-2: Build faction standings string for DM context."""
    try:
        reputations = get_all_reputations(neo_driver)
        return build_reputation_context(reputations)
    except Exception:
        return ""


# ==========================================
# RP-1/2/3: Faction Reputation Endpoints
# ==========================================

class ReputationUpdateRequest(BaseModel):
    faction_id: str
    delta: int
    reason: str = ""

@app.post("/api/reputation/update")
def update_faction_reputation(req: ReputationUpdateRequest):
    result = update_reputation(neo_driver, req.faction_id, req.delta)
    if result:
        change_word = "increased" if req.delta > 0 else "decreased"
        journal_engine.add_entry(
            "event",
            f"Reputation {change_word}: {result['name']}",
            f"{req.reason or 'Reputation changed'} ({'+' if req.delta > 0 else ''}{req.delta}). New standing: {result['reputation']}/100",
            ["reputation"],
        )
        save_journal(db, journal_engine)
        asyncio.create_task(push_notification(
            "Reputation Changed",
            f"{result['name']}: {result['reputation']}/100",
            "info",
        ))
    return result or {"error": "Faction not found"}

@app.get("/api/reputation")
def get_reputations():
    from core.reputation import reputation_label
    reputations = get_all_reputations(neo_driver)
    return [{"id": r["id"], "name": r["name"], "reputation": r["reputation"], "label": reputation_label(r["reputation"])} for r in reputations]


# ==========================================
# WB-1: World Builder Initialization
# ==========================================

class WorldInitRequest(BaseModel):
    world_name: str = "The Unnamed Realm"
    tone: str = "heroic"
    starting_region: str = "The Starting Lands"
    faction_count: int = 2

@app.post("/api/world/initialize")
async def initialize_world(req: WorldInitRequest):
    """WB-1: Generate starting factions and a seed location for a new campaign world."""
    results = {"world_name": req.world_name, "tone": req.tone, "factions": [], "location": None}

    # Generate starting region location
    try:
        from generators.map_gen import MapGenerator as _MapGen
        mg = _MapGen(vault, llm_router)
        loc_path = await mg.generate_location(req.starting_region, "Settlement")
        results["location"] = {"name": req.starting_region, "vault_path": loc_path}
    except Exception as e:
        results["location_error"] = str(e)

    # Generate N starting factions
    for i in range(max(1, min(req.faction_count, 4))):
        tones = {"heroic": "noble", "dark": "criminal", "political": "merchant", "arcane": "mage"}
        guild_type = tones.get(req.tone, "merchant")
        try:
            faction = await faction_gen.generate_faction(
                region=req.starting_region,
                guild_type=guild_type,
                ideological_seed=f"{req.tone} world, faction {i + 1}",
            )
            if faction:
                results["factions"].append({"name": faction.get("name"), "id": faction.get("id")})
        except Exception as e:
            results["factions"].append({"error": str(e)})

    asyncio.create_task(push_notification(
        "World Created",
        f"'{req.world_name}' initialized with {len(results['factions'])} factions",
        "success",
    ))
    return results


# WB-2: Seed world state from existing Obsidian vault files

@app.post("/api/world/seed_from_vault")
async def seed_from_vault():
    """WB-2: Scan vault markdown files and create Neo4j entity nodes from frontmatter."""
    import os, re
    vault_path = vault.vault_path
    seeded = []
    errors = []
    entity_type_map = {
        "npc": "npc", "character": "npc", "faction": "faction",
        "settlement": "settlement", "location": "settlement",
        "quest": "quest_opportunity", "world": "world",
    }

    for root, _, files in os.walk(vault_path):
        for fname in files:
            if not fname.endswith(".md"):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    content = f.read()
                # Extract YAML frontmatter
                match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
                if not match:
                    continue
                fm_text = match.group(1)
                fm = {}
                for line in fm_text.splitlines():
                    if ":" in line:
                        k, _, v = line.partition(":")
                        fm[k.strip()] = v.strip()

                raw_type = fm.get("type", "").lower()
                entity_type = entity_type_map.get(raw_type)
                if not entity_type:
                    continue

                name = fm.get("name") or fname.replace(".md", "")
                from core.world_state.schema import create_entity_id, EntityType
                etype = EntityType(entity_type) if entity_type in [e.value for e in EntityType] else EntityType.WORLD
                entity_id = create_entity_id(etype)
                patch = {"id": entity_id, "entity_type": entity_type, "name": name, "source": "vault_seed"}
                patch.update({k: v for k, v in fm.items() if k not in ("type", "name")})
                await state_manager.apply_patch(entity_id, patch, source="vault_seed", event_type="seed")
                seeded.append({"name": name, "type": entity_type, "id": entity_id})
            except Exception as e:
                errors.append({"file": fname, "error": str(e)})

    return {"seeded": len(seeded), "entities": seeded[:20], "errors": errors[:5]}


# ==========================================
# CS-1/2/3: Campaign Save / Load / Export
# ==========================================

import datetime

def _build_campaign_bundle() -> dict:
    """CS-1: Collect all current campaign state into a portable dict."""
    character = load_character(db)
    return {
        "version": "1.1",
        "saved_at": datetime.datetime.utcnow().isoformat(),
        "character_name": character.get("name", "") if character else "",
        "character": character,
        "inventory": [i.model_dump() for i in inventory_engine.items],
        "gold": trading_engine.player_gold,
        "location": nav_engine.player_location,
        "journal_entries": [
            {"id": e.id, "category": e.category, "title": e.title,
             "content": e.content, "tags": e.tags, "timestamp": e.timestamp}
            for e in journal_engine.entries
        ],
        "journal_decisions": journal_engine.decisions,
        "story_arcs": story_gen.active_arcs,
    }


def _restore_campaign_bundle(bundle: dict):
    """CS-2: Restore all state from a bundle dict."""
    if bundle.get("character"):
        save_character(db, bundle["character"])

    # Inventory
    inventory_engine.items.clear()
    for item_dict in bundle.get("inventory", []):
        try:
            inventory_engine.items.append(InventoryItem(**item_dict))
        except Exception:
            pass
    save_inventory(db, inventory_engine)

    # Gold + location
    if bundle.get("gold") is not None:
        trading_engine.player_gold = int(bundle["gold"])
    if bundle.get("location"):
        nav_engine.player_location = bundle["location"]
    save_player(db, trading_engine.player_gold, nav_engine.player_location)

    # Journal
    from core.mechanics.journal import JournalEntry
    journal_engine.entries.clear()
    for e in bundle.get("journal_entries", []):
        entry = JournalEntry(
            category=e.get("category", "event"),
            title=e.get("title", ""),
            content=e.get("content", ""),
            tags=e.get("tags", []),
        )
        entry.id = e.get("id", entry.id)
        entry.timestamp = e.get("timestamp", entry.timestamp)
        journal_engine.entries.append(entry)
    journal_engine.decisions = bundle.get("journal_decisions", [])
    save_journal(db, journal_engine)

    # Story arcs
    story_gen.active_arcs = bundle.get("story_arcs", [])
    save_story_arcs(db, story_gen.active_arcs)


@app.get("/api/campaign/export")
def export_campaign():
    """CS-1: Export full campaign state as a JSON bundle."""
    return _build_campaign_bundle()


class ImportRequest(BaseModel):
    bundle: dict

@app.post("/api/campaign/import")
def import_campaign(req: ImportRequest):
    """CS-2: Restore campaign from a previously exported bundle."""
    try:
        _restore_campaign_bundle(req.bundle)
        return {"status": "restored", "character": req.bundle.get("character_name", "unknown")}
    except Exception as e:
        return {"error": str(e)}


class SaveSlotRequest(BaseModel):
    slot_name: str

@app.post("/api/campaign/save_slot")
def save_slot(req: SaveSlotRequest):
    """CS-3: Save current state to a named slot."""
    bundle = _build_campaign_bundle()
    save_campaign_slot(db, req.slot_name, bundle)
    return {"saved": req.slot_name, "saved_at": bundle["saved_at"]}

@app.post("/api/campaign/load_slot/{slot_name}")
def load_slot(slot_name: str):
    """CS-3: Restore state from a named slot."""
    bundle = load_campaign_slot(db, slot_name)
    if not bundle:
        return {"error": f"Slot '{slot_name}' not found"}
    try:
        _restore_campaign_bundle(bundle)
        return {"status": "loaded", "slot": slot_name, "character": bundle.get("character_name", "")}
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/campaigns")
def list_slots():
    """CS-3: List all available save slots."""
    return list_campaign_slots(db)


app.include_router(router, prefix="/api")

# Serve built React frontend — only mounts if the dist folder exists
_DIST = Path(__file__).parent.parent.parent / "client" / "dist"
if _DIST.exists():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="frontend")
