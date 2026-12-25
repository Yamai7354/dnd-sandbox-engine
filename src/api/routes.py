# ── Load .env before any module-level env var reads ────────────────────────
# When started via `python -m uvicorn api.routes:app`, main.py is skipped,
# so load_dotenv() never runs.  We do it here instead.
from pathlib import Path as _Path
from dotenv import load_dotenv as _load_dotenv
_load_dotenv(_Path(__file__).resolve().parents[2] / ".env")
del _Path, _load_dotenv
# ────────────────────────────────────────────────────────────────────────────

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
    record_mechanic_event, load_mechanic_events,
)
from core.combat.engine import CombatEngine as _CombatEngine
from core.npc_memory import ingest_npc_exchange, retrieve_npc_memory
from core.reputation import (
    get_all_reputations, update_reputation, build_reputation_context, get_trade_modifier,
)
from core import interview as interview_engine
from core.interview import INTERVIEW_STEPS
try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None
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
from generators.location_generator import LocationGenerator
from core.map_engine import MapEngine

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
# Neo4j connection — Bolt 5 always requires an AUTH message even when the
# server has auth disabled (NEO4J_AUTH=none). Pass credentials explicitly;
# a no-auth server accepts any credentials, an auth-enabled server validates them.
_neo4j_uri  = os.getenv("NEO4J_URI",      "bolt://localhost:7687")
_neo4j_user = os.getenv("NEO4J_USER",     "neo4j")
_neo4j_pass = os.getenv("NEO4J_PASSWORD", "memorygraphdev")
neo_driver  = (
    GraphDatabase.driver(_neo4j_uri, auth=(_neo4j_user, _neo4j_pass))
    if GraphDatabase is not None and os.getenv("NEO4J_ENABLED", "").lower() in ("1", "true", "yes")
    else None
)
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
faction_gen  = FactionGenerator(vault, llm_router, state_manager, faction_manager)
map_engine   = MapEngine(neo_driver, vault)
location_gen = LocationGenerator(vault, llm_router, state_manager)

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
    """Fire-and-forget: ingest one DM exchange into MGL episodic memory then run the pipeline.

    reflect_first=False: MGL's reflection service currently writes hardcoded boilerplate
    (developer scaffold text) rather than LLM-generated insights. Leaving it on would flood
    the vector index with identical noise nodes. Promotion still runs, which extracts real
    facts and rules from the actual episode events.
    """
    episode_id = str(uuid.uuid4())
    # Build a short human-readable summary so the episode is identifiable in the graph.
    summary = (dm_text[:180].rsplit(" ", 1)[0] + "…") if len(dm_text) > 180 else dm_text
    payload = {
        "namespace": _MGL_NAMESPACE,
        "project_id": _MGL_PROJECT,
        "session_id": _MGL_SESSION,
        "episode_id": episode_id,
        "summary": summary,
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
        "reflect_first": True,  # LLM-powered reflection now active — see MGL reflection_service.py
    }
    async with httpx.AsyncClient() as client:
        try:
            await client.post(f"{_MGL_URL}/ingest/chat", json=payload, timeout=10)
        except Exception as e:
            print(f"MGL ingest failed (non-critical): {e}")
            return  # Don't run pipeline if episode was never stored
        try:
            # 60s: pipeline includes LLM reflection (up to 30s) + Neo4j promotion overhead
            await client.post(f"{_MGL_URL}/pipeline/episode", json=pipeline_payload, timeout=60)
        except Exception as e:
            print(f"MGL pipeline failed (non-critical, episode stored): {e}")


class AskRequest(BaseModel):
    question: str
    location_focus: str = "Locations" # e.g., 'Locations/Riverwood' to target RAG
    genre: str = ""  # campaign genre key, injected into DM context

class RollRequest(BaseModel):
    sides: int = 20
    modifier: int = 0

@app.post("/api/roll")
def roll_dice(req: RollRequest):
    result = dice_engine.roll(sides=req.sides, modifier=req.modifier)
    record_mechanic_event(
        db,
        "dice_roll",
        f"d{result['sides']} roll",
        f"Rolled {result['base']} + {result['modifier']} = {result['total']}.",
        result,
    )
    return result

@app.get("/api/events/recent")
def get_recent_events(limit: int = 10):
    limit = max(1, min(50, limit))
    return list(reversed(load_mechanic_events(db)[-limit:]))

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
    play_state_context = _build_play_state_context()
    session_notes = load_session_notes(db)
    foreshadowing_ledger = load_foreshadowing_ledger(db)
    active_seeds = [s for s in foreshadowing_ledger if not s.get("resolved")]
    world_intrusion = load_world_intrusion(db)
    if world_intrusion:
        save_world_intrusion(db, "")

    # Build map context: find current location node by nav_engine's location string
    _current_loc = map_engine.find_location_by_name(nav_engine.player_location)
    _map_ctx = map_engine.build_map_snapshot(
        current_location_id=_current_loc["id"] if _current_loc else None
    )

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
            mechanic_context=play_state_context,
            map_context=_map_ctx,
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
    play_state_context = _build_play_state_context()

    # Load continuity context (generated async from previous exchanges)
    session_notes = load_session_notes(db)
    foreshadowing_ledger = load_foreshadowing_ledger(db)
    active_seeds = [s for s in foreshadowing_ledger if not s.get("resolved")]
    world_intrusion = load_world_intrusion(db)
    if world_intrusion:
        save_world_intrusion(db, "")  # consume — used once per exchange

    _current_loc_s = map_engine.find_location_by_name(nav_engine.player_location)
    _map_ctx_s = map_engine.build_map_snapshot(
        current_location_id=_current_loc_s["id"] if _current_loc_s else None
    )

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
                mechanic_context=play_state_context,
                map_context=_map_ctx_s,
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
                asyncio.create_task(dm_engine._check_theme_alignment(answer, arc_context, req.genre))
            # Continuity systems — run async, ready for next exchange
            asyncio.create_task(_update_session_notes(req.question, answer))
            asyncio.create_task(_update_foreshadowing_ledger(req.question, answer))
            _exchange_count += 1
            if _exchange_count % random.randint(3, 5) == 0:
                asyncio.create_task(_generate_world_intrusion())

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

@app.get("/api/quests")
def list_quests():
    try:
        rows = state_manager._run_cypher(
            "MATCH (n {entity_type: 'quest_opportunity'}) WHERE n.status <> 'complete' "
            "RETURN n.id AS id, n.name AS name, n.status AS status, n.priority AS priority, "
            "n.who_involved AS who_involved, n.what_needed AS what_needed, n.why_matters AS why_matters "
            "ORDER BY n.priority DESC LIMIT 20"
        )
        return [dict(r) for r in rows]
    except Exception:
        return []


@app.post("/api/quests/{quest_id}/complete")
async def complete_quest(quest_id: str):
    rows = state_manager._run_cypher(
        "MATCH (n {entity_type: 'quest_opportunity'}) WHERE n.id = $qid "
        "SET n.status = 'complete' RETURN n.name AS name, n.priority AS priority",
        qid=quest_id,
    )
    if not rows:
        return {"error": "Quest not found"}

    quest_name = rows[0].get("name", "Quest")
    xp_reward = 50 + (rows[0].get("priority") or 1) * 100

    character = load_character(db)
    if character:
        combat_engine.award_xp(character, xp_reward)
        save_character(db, character)
        journal_engine.add_entry(
            "event", f"Quest Complete: {quest_name}",
            f"Completed. Gained {xp_reward} XP.", ["quest"],
        )
        save_journal(db, journal_engine)

    asyncio.create_task(push_notification("✅ Quest Complete!", f"{quest_name} — +{xp_reward} XP", "success"))
    record_mechanic_event(
        db,
        "quest_complete",
        f"Quest complete: {quest_name}",
        f"{quest_name} completed. Awarded {xp_reward} XP.",
        {"quest_name": quest_name, "xp_awarded": xp_reward},
    )
    return {"status": "complete", "quest_name": quest_name, "xp_awarded": xp_reward}


@app.post("/api/quests/generate")
async def generate_quest():
    location = nav_engine.player_location or "the region"
    prompt = (
        f"Generate a compelling D&D quest hook for a party in '{location}'. "
        "Return ONLY valid JSON with these keys: "
        '"name" (short quest title), "who_involved" (array of 1-2 names/groups), '
        '"what_needed" (one sentence: the task), "why_matters" (one sentence: the stakes).'
    )
    try:
        raw = await llm_router.generate_text(
            prompt, task_type="story",
            system_prompt="You are a D&D quest designer. Return valid JSON only.",
        )
        clean = raw.strip().replace("```json", "").replace("```", "")
        quest_data = json.loads(clean)

        from core.world_state.schema import create_entity_id, EntityType
        quest_id = create_entity_id(EntityType.QUEST_OPPORTUNITY)
        patch = {
            "id": quest_id,
            "entity_type": "quest_opportunity",
            "name": quest_data.get("name", f"Quest in {location}"),
            "who_involved": quest_data.get("who_involved", []),
            "what_needed": quest_data.get("what_needed", ""),
            "why_matters": quest_data.get("why_matters", ""),
            "priority": 1,
            "status": "open",
        }
        await state_manager.apply_patch(quest_id, patch, event_type="quest_created", description="Player-requested quest")
        asyncio.create_task(push_notification("📜 New Quest", patch["name"], "info"))
        return patch
    except Exception as e:
        return {"error": str(e)}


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
# Developer Tools
# ==========================================

@app.get("/api/dev/llm")
def dev_llm_status():
    """Return current LLM routing profile and all available profiles."""
    return llm_router.status()

class LLMSwitchRequest(BaseModel):
    profile: str  # "mac" | "desktop" | "split"

@app.post("/api/dev/llm/switch")
def dev_llm_switch(req: LLMSwitchRequest):
    """Hot-swap the active LLM routing profile without restarting the server."""
    try:
        return llm_router.switch_profile(req.profile)
    except ValueError as e:
        return {"error": str(e)}

class LLMModelRequest(BaseModel):
    role: str   # "story" | "logic"
    model: str

@app.post("/api/dev/llm/model")
def dev_llm_set_model(req: LLMModelRequest):
    """Override the active story or logic model name without changing the endpoint."""
    try:
        return llm_router.set_model(req.role, req.model)
    except ValueError as e:
        return {"error": str(e)}

@app.post("/api/dev/llm/test")
async def dev_llm_test():
    """Send a minimal ping to both active endpoints and report latency."""
    import time
    results = {}
    for task_type, label in [("story", "story"), ("memory", "logic")]:
        start = time.monotonic()
        try:
            await llm_router.generate_text("Say only the word PONG.", task_type=task_type)
            results[label] = {"ok": True, "ms": round((time.monotonic() - start) * 1000)}
        except Exception as e:
            results[label] = {"ok": False, "ms": round((time.monotonic() - start) * 1000), "error": str(e)}
    return results


@app.get("/api/dev/logs")
def dev_llm_logs():
    """Return recent LLM call log (newest first)."""
    return llm_router.get_call_log()


@app.get("/api/dev/errors")
def dev_llm_errors():
    """Return failed LLM calls from the call log."""
    return [e for e in llm_router.get_call_log() if not e.get("ok")]


@app.get("/api/dev/services")
async def dev_services():
    """Ping all connected services and return health status."""
    import time as _t
    results = []

    # API server itself — always online if we're responding
    results.append({"name": "API Server", "ok": True, "ms": 0, "url": "http://0.0.0.0:8000"})

    # Neo4j
    t = _t.monotonic()
    try:
        with neo_driver.session() as s:
            s.run("RETURN 1")
        results.append({"name": "Neo4j", "ok": True, "ms": round((_t.monotonic() - t) * 1000), "url": _neo4j_uri})
    except Exception as e:
        results.append({"name": "Neo4j", "ok": False, "error": str(e)[:80], "ms": round((_t.monotonic() - t) * 1000), "url": _neo4j_uri})

    # Memory Graph Library
    t = _t.monotonic()
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(f"{_MGL_URL}/health", timeout=3)
        results.append({"name": "MGL Memory", "ok": r.status_code < 400, "ms": round((_t.monotonic() - t) * 1000), "url": _MGL_URL})
    except Exception:
        results.append({"name": "MGL Memory", "ok": False, "error": "unreachable", "ms": round((_t.monotonic() - t) * 1000), "url": _MGL_URL})

    # LM Studio — Story endpoint
    profile = llm_router.profiles[llm_router._active]
    story_base = profile["story_url"].replace("/v1", "")
    t = _t.monotonic()
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(f"{story_base}/v1/models", timeout=5)
        results.append({"name": "LM Story", "ok": r.status_code == 200, "ms": round((_t.monotonic() - t) * 1000), "url": profile["story_url"]})
    except Exception:
        results.append({"name": "LM Story", "ok": False, "error": "unreachable", "ms": round((_t.monotonic() - t) * 1000), "url": profile["story_url"]})

    # LM Studio — Logic endpoint (skip latency check if same server as story)
    logic_base = profile["logic_url"].replace("/v1", "")
    if logic_base != story_base:
        t = _t.monotonic()
        try:
            async with httpx.AsyncClient() as c:
                r = await c.get(f"{logic_base}/v1/models", timeout=5)
            results.append({"name": "LM Logic", "ok": r.status_code == 200, "ms": round((_t.monotonic() - t) * 1000), "url": profile["logic_url"]})
        except Exception:
            results.append({"name": "LM Logic", "ok": False, "error": "unreachable", "ms": round((_t.monotonic() - t) * 1000), "url": profile["logic_url"]})
    else:
        last = results[-1]
        results.append({"name": "LM Logic", "ok": last["ok"], "ms": last.get("ms", 0), "url": profile["logic_url"], "note": "same server as Story"})

    return results


@app.get("/api/dev/processes")
def dev_processes():
    """Return relevant running system processes."""
    import subprocess, platform, json as _json
    procs = []
    try:
        if platform.system() == "Windows":
            script = (
                "Get-Process | Where-Object { $_.ProcessName -match 'python|java|node|docker|neo4j|lmstudio' } | "
                "ForEach-Object { [PSCustomObject]@{ "
                "  pid  = $_.Id; "
                "  name = $_.ProcessName; "
                "  cpu  = [math]::Round($(if ($_.CPU) { [double]$_.CPU } else { 0 }), 1); "
                "  mem_mb = [math]::Round($_.WorkingSet64 / 1MB, 1) "
                "} } | ConvertTo-Json"
            )
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", script],
                text=True, timeout=8, stderr=subprocess.DEVNULL,
            )
            data = _json.loads(out)
            if isinstance(data, dict):
                data = [data]
            for p in data:
                procs.append({
                    "pid":    p.get("pid"),
                    "name":   p.get("name"),
                    "cpu":    p.get("cpu", 0) or 0,
                    "mem_mb": p.get("mem_mb", 0) or 0,
                })
    except Exception as e:
        procs = [{"name": "error", "pid": None, "cpu": 0, "mem_mb": 0, "error": str(e)[:100]}]
    return procs


@app.get("/api/dev/models")
async def dev_available_models():
    """Fetch model list currently loaded in the active LM Studio endpoints."""
    profile = llm_router.profiles[llm_router._active]
    result: dict = {}
    seen_urls: dict = {}
    for role, url_key in [("story", "story_url"), ("logic", "logic_url")]:
        url = profile[url_key]
        base = url.replace("/v1", "")
        if base in seen_urls:
            result[role] = seen_urls[base]
            continue
        try:
            async with httpx.AsyncClient() as c:
                r = await c.get(f"{base}/v1/models", timeout=5)
            if r.status_code == 200:
                models = [m["id"] for m in r.json().get("data", [])]
            else:
                models = []
        except Exception:
            models = []
        seen_urls[base] = models
        result[role] = models
    return result


# ==========================================
# Phase 6B: Depth & Systems Endpoints
# ==========================================

# --- GP-B1/B2/B3: Navigation & Movement ---

@app.get("/api/travel/destinations")
def get_travel_destinations():
    """
    All discovered map locations (excluding the current one) with travel info.
    Shape: {id, name, kind, region, distance, travel_hours, locked, lock_reason, danger}
    """
    current_name = nav_engine.player_location
    current_loc  = map_engine.find_location_by_name(current_name)
    all_locs     = map_engine.get_discovered_locations()
    results      = []

    for loc in all_locs:
        if loc.get("name") == current_name:
            continue
        travel_days = None
        if current_loc:
            try:
                travel_days = map_engine.get_travel_time(current_loc["id"], loc["id"])
            except Exception:
                pass
        results.append({
            "id":           loc["id"],
            "name":         loc["name"],
            "kind":         loc.get("kind", "wilderness"),
            "region":       loc.get("region", ""),
            "distance":     travel_days,                                        # in days
            "travel_hours": round(travel_days * 8) if travel_days else None,    # 8h/day
            "locked":       not loc.get("accessible", True),
            "lock_reason":  loc.get("access_condition", ""),
            "danger":       loc.get("danger_level", 1),
            "x":            loc.get("x", 0),
            "y":            loc.get("y", 0),
        })

    results.sort(key=lambda l: (l["locked"], l["distance"] or 999))
    return results


class MoveRequest(BaseModel):
    destination: str
    destination_type: str = "settlement"
    origin_type: str = "settlement"
    region_tension: int = 50

@app.post("/api/move")
async def move_player(req: MoveRequest):
    # Reject travel to locked map locations before calling nav_engine
    _dest_loc = map_engine.find_location_by_name(req.destination)
    if _dest_loc and not _dest_loc.get("accessible", True):
        cond = _dest_loc.get("access_condition") or "story progression required"
        return {"error": f"Cannot travel to {req.destination} — {cond}", "locked": True}

    # If the destination is on the map, derive region_tension from danger level
    if _dest_loc:
        req = MoveRequest(
            destination=req.destination,
            destination_type=_dest_loc.get("kind", req.destination_type),
            origin_type=req.origin_type,
            region_tension=min(100, _dest_loc.get("danger_level", 1) * 20),
        )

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

    # Award travel XP for reaching a new location
    character = load_character(db)
    if character:
        xp_result = combat_engine.award_xp(character, 5)
        save_character(db, character)
        if xp_result.get("level_up"):
            asyncio.create_task(push_notification(
                "🎉 Level Up!",
                f"You reached level {xp_result['level_up']['new_level']}!",
                "success",
            ))
        result["travel_xp"] = 5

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

    # Map integration: mark destination visited (creates vault file)
    dest_loc = map_engine.find_location_by_name(req.destination)
    if dest_loc:
        map_engine.mark_visited(dest_loc["id"])
        result["map_location_id"] = dest_loc["id"]

    return result

@app.get("/api/location")
def get_location():
    loc = map_engine.find_location_by_name(nav_engine.player_location)
    return {
        "current_location": nav_engine.player_location,
        "map_location_id": loc["id"] if loc else None,
    }


# ── Map API ───────────────────────────────────────────────────────────────────

class CreateLocationRequest(BaseModel):
    name: str
    kind: str = "wilderness"
    x: int = 0
    y: int = 0
    region: str = ""
    description: str = ""
    atmosphere: str = ""
    danger_level: int = 1
    discovered: bool = False
    accessible: bool = True
    access_condition: str = ""

class ConnectLocationsRequest(BaseModel):
    from_id: str
    to_id: str
    travel_days: float = 1.0
    path_type: str = "road"

class GenerateLocationRequest(BaseModel):
    kind: str = "wilderness"
    x: int = 0
    y: int = 0
    danger_level: int = 2
    region_context: str = ""
    genre: str = ""
    connect_to_id: str = ""
    connect_travel_days: float = 1.0

class SetAccessRequest(BaseModel):
    accessible: bool
    condition: str = ""

class ClearRoomRequest(BaseModel):
    looted: bool = False

class CreateThreatRequest(BaseModel):
    name: str
    kind: str = "patrol"
    strength: int = 2
    description: str = ""
    room_id: str = ""


@app.get("/api/map")
def get_map():
    """Full map payload: all locations + connections for frontend rendering."""
    return map_engine.get_map_data()


@app.get("/api/map/snapshot")
def get_map_snapshot():
    """Text map snapshot (useful for debugging what the DM sees)."""
    loc = map_engine.find_location_by_name(nav_engine.player_location)
    return {"snapshot": map_engine.build_map_snapshot(
        current_location_id=loc["id"] if loc else None
    )}


@app.get("/api/map/threats")
def get_map_threats():
    return {"threats": map_engine.get_all_active_threats()}


@app.post("/api/map/location")
def create_map_location(req: CreateLocationRequest):
    loc = map_engine.create_location(req.model_dump())
    return loc


@app.get("/api/map/location/{location_id}")
def get_map_location(location_id: str):
    loc = map_engine.get_location(location_id)
    if not loc:
        return {"error": "Location not found"}, 404
    threats = map_engine.get_location_threats(location_id)
    adjacent = map_engine.get_adjacent_locations(location_id)
    rooms = (map_engine.get_dungeon_rooms(location_id)
             if loc.get("kind") == "dungeon" else [])
    return {**loc, "threats": threats, "adjacent": adjacent, "rooms": rooms}


@app.post("/api/map/location/{location_id}/discover")
def discover_location(location_id: str):
    map_engine.mark_discovered(location_id)
    return {"ok": True, "location_id": location_id}


@app.post("/api/map/location/{location_id}/visit")
def visit_location(location_id: str):
    map_engine.mark_visited(location_id)
    return {"ok": True, "location_id": location_id}


@app.post("/api/map/location/{location_id}/access")
def set_location_access(location_id: str, req: SetAccessRequest):
    map_engine.set_accessible(location_id, req.accessible, req.condition)
    return {"ok": True}


@app.post("/api/map/connect")
def connect_locations(req: ConnectLocationsRequest):
    map_engine.connect_locations(req.from_id, req.to_id, req.travel_days, req.path_type)
    return {"ok": True}


@app.get("/api/map/travel-time")
def map_travel_time(from_id: str, to_id: str):
    days = map_engine.get_travel_time(from_id, to_id)
    return {"travel_days": days}


@app.post("/api/map/generate")
async def generate_location(req: GenerateLocationRequest):
    """LLM-generate a new location, persist to Neo4j + vault, optionally connect."""
    nearby = [
        l["name"] for l in map_engine.get_discovered_locations()
    ]
    data = await location_gen.generate_location(
        region_context  = req.region_context or (
            vault.load_world_context("Worlds")[:400] if vault else ""),
        nearby_names    = nearby,
        kind            = req.kind,
        danger_level    = req.danger_level,
        x               = req.x,
        y               = req.y,
        genre           = req.genre,
    )
    loc = map_engine.create_location(data)

    # Auto-generate dungeon rooms if kind == dungeon
    if req.kind == "dungeon":
        rooms = map_engine.generate_dungeon_rooms(loc["id"])
        asyncio.create_task(_describe_dungeon_rooms(loc, rooms))

    # Create threats returned by LLM
    for t in data.get("threats", []):
        map_engine.create_threat(loc["id"], t)

    # Connect to an existing location if requested
    if req.connect_to_id:
        map_engine.connect_locations(
            req.connect_to_id, loc["id"], req.connect_travel_days
        )

    map_engine.sync_location_to_vault(loc["id"])
    return loc


async def _describe_dungeon_rooms(loc: dict, rooms: list):
    """Fire-and-forget: ask LLM to fill in dungeon room descriptions."""
    try:
        described = await location_gen.generate_dungeon_descriptions(
            dungeon_name        = loc["name"],
            dungeon_description = loc.get("description", ""),
            rooms               = rooms,
        )
        for room in described:
            if room.get("description"):
                map_engine.update_room(room["id"], {"description": room["description"]})
    except Exception as e:
        print(f"[map] dungeon description task failed: {e}")


@app.get("/api/map/dungeon/{dungeon_id}")
def get_dungeon(dungeon_id: str):
    loc   = map_engine.get_location(dungeon_id)
    rooms = map_engine.get_dungeon_rooms(dungeon_id)
    conns = map_engine.get_room_connections(dungeon_id)
    return {"location": loc, "rooms": rooms, "connections": conns}


@app.post("/api/map/room/{room_id}/clear")
def clear_room(room_id: str, req: ClearRoomRequest):
    map_engine.clear_room(room_id, req.looted)
    return {"ok": True}


@app.post("/api/map/location/{location_id}/threat")
def add_threat(location_id: str, req: CreateThreatRequest):
    threat = map_engine.create_threat(
        location_id, req.model_dump(),
        room_id=req.room_id or None,
    )
    return threat


@app.post("/api/map/threat/{threat_id}/resolve")
def resolve_threat(threat_id: str):
    map_engine.resolve_threat(threat_id)
    return {"ok": True}


@app.get("/api/map/adjacent")
def get_adjacent(location_id: str = ""):
    """Return locations adjacent to a given id, or to the current player location."""
    if not location_id:
        loc = map_engine.find_location_by_name(nav_engine.player_location)
        location_id = loc["id"] if loc else ""
    if not location_id:
        return {"adjacent": []}
    return {"adjacent": map_engine.get_adjacent_locations(location_id)}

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


# IG-60/61: Material and Modification Systems
from generators.item_gen import ItemGenerator as _ItemGen, MATERIALS, MODIFICATIONS

@app.get("/api/items/materials")
def list_materials():
    """IG-60: Return all available materials with descriptions and stat effects."""
    return _ItemGen.list_materials()

@app.get("/api/items/modifications")
def list_modifications():
    """IG-61: Return all available modifications and what they apply to."""
    return _ItemGen.list_modifications()

class MaterialForgeRequest(BaseModel):
    category: str          # weapon | armor | utility
    material: str          # must exist in MATERIALS
    origin_context: str = ""
    owner_id: str = ""

@app.post("/api/items/forge/material")
async def forge_material_item(req: MaterialForgeRequest):
    """IG-60: Generate an item from a specific material."""
    if req.material not in MATERIALS:
        return {"error": f"Unknown material '{req.material}'. Available: {list(MATERIALS.keys())}"}
    generator = _ItemGen(state_manager)
    character = load_character(db)
    owner = req.owner_id or (character["id"] if character else None)
    result = await generator.generate_material_item(
        category=req.category,
        material=req.material,
        origin_context=req.origin_context or f"{req.category} forged from {req.material}",
        owner_id=owner,
    )
    if not result:
        return {"error": "Forge failed — check LLM availability"}
    # Add to inventory if there's a character
    if character:
        inv_item = InventoryItem(
            id=result["id"],
            name=result.get("name", "Unknown"),
            item_category=req.category,
            weight=result.get("weight", 1.0),
            rarity=result.get("rarity", "Common"),
        )
        inventory_engine.add_item(inv_item)
        save_inventory(db, inventory_engine)
    asyncio.create_task(push_notification(
        "⚒ Item Forged",
        f"{result.get('name', 'Item')} crafted from {req.material}.",
        "success",
    ))
    return result

class ModificationRequest(BaseModel):
    modification_type: str   # must exist in MODIFICATIONS

@app.post("/api/items/{item_id}/modify")
async def modify_item(item_id: str, req: ModificationRequest):
    """IG-61: Apply a modification to an existing item."""
    if req.modification_type not in MODIFICATIONS:
        return {"error": f"Unknown modification '{req.modification_type}'. Available: {list(MODIFICATIONS.keys())}"}
    generator = _ItemGen(state_manager)
    result = await generator.apply_modification(item_id, req.modification_type)
    if result and not result.get("error"):
        asyncio.create_task(push_notification(
            "⚙ Item Modified",
            f"'{req.modification_type.replace('_', ' ').title()}' applied successfully.",
            "success",
        ))
    return result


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
    character = load_character(db)
    if character:
        if req.skill_name:
            new_mod = combat_engine.track_skill_use(character, req.skill_name, result.get("passed", False))
            if new_mod is not None:
                result["skill_improved"] = True
                result["new_modifier"] = new_mod
        if result.get("passed"):
            xp_result = combat_engine.award_xp(character, 10)
            result["xp_earned"] = 10
            if xp_result.get("level_up"):
                result["level_up"] = xp_result["level_up"]
        save_character(db, character)
    skill_label = req.skill_name or "ability"
    outcome = "succeeded" if result.get("passed") else "failed"
    record_mechanic_event(
        db,
        "skill_check",
        f"{skill_label.title()} check",
        f"{skill_label.title()} {outcome}: rolled {result['base_roll']} + {result['modifier']} = {result['total']} vs DC {result['difficulty']}.",
        result | {"skill_name": req.skill_name},
    )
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

@app.get("/api/npcs")
def list_npcs():
    try:
        rows = state_manager._run_cypher(
            "MATCH (n {entity_type: 'npc'}) "
            "RETURN n.id AS id, n.name AS name, n.race AS race, "
            "n.occupation AS occupation, n.disposition AS disposition, "
            "n.dialogue_style AS dialogue_style, n.description AS description LIMIT 50"
        )
        return [dict(r) for r in rows]
    except Exception:
        return []


class NPCTalkRequest(BaseModel):
    npc_id: str
    message: str

@app.post("/api/npc/talk")
async def npc_talk(req: NPCTalkRequest):
    rows = state_manager._run_cypher(
        "MATCH (n {entity_type: 'npc'}) WHERE n.id = $npc_id "
        "RETURN n.id AS id, n.name AS name, n.race AS race, n.occupation AS occupation, "
        "n.disposition AS disposition, n.dialogue_style AS dialogue_style, "
        "n.description AS description, n.quest_hooks AS quest_hooks",
        npc_id=req.npc_id,
    )
    if not rows:
        return {"error": "NPC not found"}

    npc = dict(rows[0])
    memories = await retrieve_npc_memory(req.npc_id, req.message, _MGL_URL, limit=3)

    raw_hooks = npc.get("quest_hooks")
    hooks = []
    if isinstance(raw_hooks, list):
        hooks = raw_hooks
    elif isinstance(raw_hooks, str):
        try:
            hooks = json.loads(raw_hooks)
        except Exception:
            hooks = [raw_hooks] if raw_hooks else []

    memory_block = (
        "\nWhat you recall from past encounters with this person:\n"
        + "\n".join(f"- {m}" for m in memories)
    ) if memories else ""

    quest_hints = (
        f"\nThings weighing on your mind: {', '.join(str(h) for h in hooks)}"
    ) if hooks else ""

    system_prompt = (
        f"You are {npc['name']}, a {npc.get('race', 'Human')} {npc.get('occupation', 'commoner')} "
        f"in a dark fantasy world.\n"
        f"Your voice: {npc.get('dialogue_style', 'plain and direct')}.\n"
        f"Your feeling toward this person right now: {npc.get('disposition', 'Neutral')}.\n"
        f"About you: {npc.get('description', '')}"
        f"{quest_hints}{memory_block}\n\n"
        f"Speak entirely in character. Be concise (2-4 sentences). "
        f"No asterisks, no stage directions, no meta-commentary."
    )

    try:
        response = await llm_router.generate_text(req.message, task_type="story", system_prompt=system_prompt)
    except Exception as e:
        return {"error": f"LLM unavailable: {e}"}

    asyncio.create_task(ingest_npc_exchange(req.npc_id, req.message, response.strip(), _MGL_URL))
    return {"npc_id": npc["id"], "npc_name": npc["name"], "response": response.strip()}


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
    record_mechanic_event(
        db,
        "time_advance",
        "World time advanced",
        f"World time advanced by {req.days} day{'s' if req.days != 1 else ''}; new tick {new_tick}.",
        {"days": req.days, "new_tick": new_tick},
    )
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
        record_mechanic_event(
            db,
            "story_arc_advance",
            "Story arc advanced",
            f"Arc {arc_id} advanced to Act {result['new_act']}.",
            result,
        )
        asyncio.create_task(push_notification("Story", f"Arc advanced to Act {result['new_act']}", "info"))
    return result or {"error": "Arc not found"}

@app.post("/api/story/resolve/{arc_id}")
async def resolve_story_arc(arc_id: str):
    result = await story_gen.resolve_arc(arc_id)
    if result:
        save_story_arcs(db, story_gen.active_arcs)
        record_mechanic_event(
            db,
            "story_arc_resolve",
            "Story arc resolved",
            f"{result.get('title', arc_id)} resolved.",
            result,
        )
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

class CombatSpellRequest(BaseModel):
    spell_name: str
    target_id: str = ""

class CombatItemRequest(BaseModel):
    item_id: str
    item_name: str = ""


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
    record_mechanic_event(
        db,
        "combat_start",
        "Combat started",
        f"Combat started against {enemies[0].get('name', 'unknown')}.",
        {"combat_id": state.get("combat_id"), "enemy": enemies[0].get("name", "unknown"), "difficulty": req.difficulty},
    )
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


async def _apply_faction_kill_consequences(state: dict) -> None:
    """2H: For each defeated faction-affiliated enemy, apply a reputation penalty."""
    for pid, p in state["participants"].items():
        if pid == "player" or p.get("hp", 0) > 0:
            continue
        faction_id = p.get("faction_id", "")
        if not faction_id:
            continue
        is_boss = p.get("name", "").startswith("⚑")
        delta = -30 if is_boss else -15
        try:
            result = update_reputation(neo_driver, faction_id, delta)
            if result:
                label = "champion" if is_boss else "member"
                asyncio.create_task(push_notification(
                    "⚔️ Standing Shift",
                    f"{result['name']}: {delta:+d} (killed their {label}) → {result['reputation']}/100",
                    "warning",
                ))
        except Exception:
            pass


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
    asyncio.create_task(_apply_faction_kill_consequences(state))
    return {"status": "victory", "xp_earned": xp_earned, "xp_result": xp_result, "loot": loot_drops, "log": state["log"]}


async def _handle_combat_defeat(state: dict) -> dict:
    """Defeat: roll 3 death saves. Fail any → gold penalty + XP loss."""
    import random
    state["status"] = "defeat"
    character = load_character(db)
    penalties = {}
    if character:
        character["hp"] = 1
        # Roll 3 death saves (d20 >= 10 succeeds)
        saves = [random.randint(1, 20) for _ in range(3)]
        failures = sum(1 for r in saves if r < 10)
        if failures > 0:
            gold_loss = max(5, int(trading_engine.player_gold * 0.10))
            xp_loss = min(50, character.get("xp", 0))
            trading_engine.player_gold = max(0, trading_engine.player_gold - gold_loss)
            character["xp"] = max(0, character.get("xp", 0) - xp_loss)
            save_player(db, trading_engine.player_gold, nav_engine.player_location)
            penalties = {"gold_lost": gold_loss, "xp_lost": xp_loss, "failures": failures}
        save_character(db, character)
    death_msg = (
        f"Fell in battle. Lost {penalties['gold_lost']}g and {penalties['xp_lost']} XP ({penalties['failures']} death save failure{'s' if penalties['failures'] != 1 else ''})."
        if penalties else "Fell in battle but survived by fortune."
    )
    journal_engine.add_entry("combat", "Defeat", death_msg, ["combat"])
    save_journal(db, journal_engine)
    save_combat(db, None)
    toast_msg = (f"Lost {penalties['gold_lost']}g · {penalties['xp_lost']} XP ({penalties['failures']} save{'s' if penalties['failures'] != 1 else ''} failed)"
                 if penalties else "You barely escaped with your life.")
    asyncio.create_task(push_notification("💀 Defeat", toast_msg, "warning"))
    return {"status": "defeat", "log": state["log"], "penalties": penalties}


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


async def _apply_spell_effect(spell_name: str, target_id: str, state: dict) -> dict:
    """LLM adjudicates spell effect, result applied mechanically."""
    character = load_character(db)
    level = character.get("level", 1) if character else 1
    char_class = character.get("character_class", "Wizard") if character else "Wizard"
    spell_mod = combat_engine.get_spell_info(character)["spell_mod"] if character else 0

    target = state["participants"].get(target_id, {})
    target_name = target.get("name", "self")

    prompt = (
        f"D&D 5e combat adjudication. Caster: Level {level} {char_class} (+{spell_mod} spell mod). "
        f"Spell: {spell_name}. Target: {target_name} ({target.get('hp', 0)}/{target.get('max_hp', 0)} HP). "
        f"Scale damage/healing to level {level}. Healing spells affect the caster only. "
        f"Return ONLY valid JSON: "
        f'{{\"damage\": <int>, \"healing\": <int>, \"effect\": \"<vivid one-sentence description>\"}}'
    )
    try:
        raw = await llm_router.generate_text(prompt, task_type="logic")
        clean = raw.strip()
        if "```" in clean:
            clean = clean.split("```")[1].lstrip("json").strip()
        parsed = json.loads(clean)
        damage = max(0, int(parsed.get("damage", 0)))
        healing = max(0, int(parsed.get("healing", 0)))
        description = parsed.get("effect", f"{spell_name} surges with magical energy.")
    except Exception:
        damage = random.randint(level, level * 4)
        healing = 0
        description = f"{spell_name} surges with magical energy."

    if damage > 0 and target and target_id != "player":
        target["hp"] = max(0, target["hp"] - damage)

    player = state["participants"].get("player", {})
    if healing > 0:
        player["hp"] = min(player["max_hp"], player["hp"] + healing)

    suffix = ""
    if damage > 0:
        suffix += f" ({damage} dmg)"
    if healing > 0:
        suffix += f" (+{healing} HP)"
    state["log"].append(f"✨ {description}{suffix}")
    return {"damage": damage, "healing": healing, "description": description}


async def _apply_item_effect(item_id: str, item_name: str, state: dict) -> dict:
    """Apply consumable effect in combat."""
    name_lower = item_name.lower()
    player = state["participants"].get("player", {})

    if any(w in name_lower for w in ["greater healing", "superior healing"]):
        healing = random.randint(4, 24) + 4
        player["hp"] = min(player["max_hp"], player["hp"] + healing)
        state["log"].append(f"🧪 {item_name}: healed {healing} HP ({player['hp']}/{player['max_hp']})")
        return {"healing": healing}

    if any(w in name_lower for w in ["potion", "elixir", "draught"]):
        healing = random.randint(2, 8) + 2
        player["hp"] = min(player["max_hp"], player["hp"] + healing)
        state["log"].append(f"🧪 {item_name}: healed {healing} HP ({player['hp']}/{player['max_hp']})")
        return {"healing": healing}

    if any(w in name_lower for w in ["bomb", "grenade", "flask", "alchemist"]):
        live_enemies = [pid for pid, p in state["participants"].items() if pid != "player" and p.get("hp", 0) > 0]
        if live_enemies:
            t = state["participants"][live_enemies[0]]
            dmg = random.randint(2, 12)
            t["hp"] = max(0, t["hp"] - dmg)
            state["log"].append(f"💥 {item_name}: {dmg} damage to {t['name']}")
            return {"damage": dmg}

    # LLM fallback for unknown items
    prompt = (
        f"A D&D character uses '{item_name}' in combat. Player HP: {player['hp']}/{player['max_hp']}. "
        f"Return ONLY valid JSON: {{\"healing\": <int>, \"damage\": <int>, \"effect\": \"<one sentence>\"}}"
    )
    try:
        raw = await llm_router.generate_text(prompt, task_type="logic")
        clean = raw.strip()
        if "```" in clean:
            clean = clean.split("```")[1].lstrip("json").strip()
        result = json.loads(clean)
        healing = max(0, int(result.get("healing", 0)))
        dmg = max(0, int(result.get("damage", 0)))
        desc = result.get("effect", f"Used {item_name}.")
        if healing > 0:
            player["hp"] = min(player["max_hp"], player["hp"] + healing)
        if dmg > 0:
            live_enemies = [pid for pid, p in state["participants"].items() if pid != "player" and p.get("hp", 0) > 0]
            if live_enemies:
                target = state["participants"][live_enemies[0]]
                target["hp"] = max(0, target["hp"] - dmg)
                desc += f" ({dmg} damage to {target['name']})"
        state["log"].append(f"🎒 {desc}")
        return {"healing": healing, "damage": dmg}
    except Exception:
        state["log"].append(f"🎒 Used {item_name}.")
        return {}


@app.get("/api/combat/state")
def get_combat_state():
    state = load_combat(db)
    if not state:
        return {"status": "none"}
    character = load_character(db)
    if character:
        state["spell_info"] = combat_engine.get_spell_info(character)
    return state


@app.post("/api/combat/spell")
async def combat_spell(req: CombatSpellRequest):
    state = load_combat(db)
    if not state or state.get("status") != "active":
        return {"error": "No active combat"}
    if state["current_turn"] != "player":
        return {"error": "Not player's turn"}

    character = load_character(db)
    if not character:
        return {"error": "No active character"}

    spell_info = combat_engine.get_spell_info(character)
    if not spell_info["is_caster"]:
        return {"error": f"{character.get('character_class', 'This class')} cannot cast spells."}
    if not spell_info["can_cast"]:
        return {"error": "No spell slots remaining — rest to recover them."}

    combat_engine.use_spell_slot(character)
    save_character(db, character)

    live_enemies = [pid for pid, p in state["participants"].items() if pid != "player" and p.get("hp", 0) > 0]
    target_id = req.target_id if req.target_id in state["participants"] else (live_enemies[0] if live_enemies else "player")
    effect = await _apply_spell_effect(req.spell_name, target_id, state)

    end = combat_engine.check_combat_end(state)
    if end == "victory":
        return await _handle_combat_victory(state)
    if end == "defeat":
        return await _handle_combat_defeat(state)

    combat_engine.advance_turn(state)
    state = await _resolve_enemy_turns(state)

    end = combat_engine.check_combat_end(state)
    if end == "victory":
        return await _handle_combat_victory(state)
    if end == "defeat":
        return await _handle_combat_defeat(state)

    state["spell_info"] = combat_engine.get_spell_info(load_character(db) or character)
    save_combat(db, state)
    return {"effect": effect, "state": state}


@app.post("/api/combat/item")
async def combat_item(req: CombatItemRequest):
    state = load_combat(db)
    if not state or state.get("status") != "active":
        return {"error": "No active combat"}
    if state["current_turn"] != "player":
        return {"error": "Not player's turn"}

    remove_result = inventory_engine.remove_item(req.item_id)
    if not remove_result.get("success"):
        return {"error": "Item not found in inventory"}
    save_inventory(db, inventory_engine)

    effect = await _apply_item_effect(req.item_id, req.item_name, state)

    end = combat_engine.check_combat_end(state)
    if end == "victory":
        return await _handle_combat_victory(state)
    if end == "defeat":
        return await _handle_combat_defeat(state)

    combat_engine.advance_turn(state)
    state = await _resolve_enemy_turns(state)

    end = combat_engine.check_combat_end(state)
    if end == "victory":
        return await _handle_combat_victory(state)
    if end == "defeat":
        return await _handle_combat_defeat(state)

    save_combat(db, state)
    return {"effect": effect, "state": state}


@app.post("/api/combat/dodge")
async def combat_dodge():
    state = load_combat(db)
    if not state or state.get("status") != "active":
        return {"error": "No active combat"}
    if state["current_turn"] != "player":
        return {"error": "Not player's turn"}

    player = state["participants"]["player"]
    player.setdefault("status_effects", [])
    if "dodging" not in player["status_effects"]:
        player["status_effects"].append("dodging")
    state["log"].append("🛡 You take the Dodge action — enemies must roll at disadvantage.")

    combat_engine.advance_turn(state)
    state = await _resolve_enemy_turns(state)
    player["status_effects"] = [s for s in player.get("status_effects", []) if s != "dodging"]

    end = combat_engine.check_combat_end(state)
    if end == "victory":
        return await _handle_combat_victory(state)
    if end == "defeat":
        return await _handle_combat_defeat(state)

    save_combat(db, state)
    return {"state": state}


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
# Rest Mechanic (2F)
# ==========================================

@app.post("/api/rest/short")
async def short_rest():
    character = load_character(db)
    if not character:
        return {"error": "No active character"}

    level = character.get("level", 1)
    char_class = character.get("character_class", "Fighter")
    con_mod = character.get("stat_modifiers", {}).get("constitution", 0)

    from core.combat.engine import _CLASS_HIT_DIE
    hit_die = _CLASS_HIT_DIE.get(char_class, 8)
    rolls = [random.randint(1, hit_die) for _ in range(max(1, level // 4))]
    hp_restored = max(1, sum(rolls) + con_mod * len(rolls))

    old_hp = character.get("hp", 1)
    character["hp"] = min(character.get("max_hp", 10), old_hp + hp_restored)
    actual = character["hp"] - old_hp

    # Warlocks recover all spell slots on short rest
    spell_info = combat_engine.get_spell_info(character)
    slots_restored = 0
    if char_class == "Warlock" and spell_info["is_caster"]:
        combat_engine.restore_spell_slots(character, full=True)
        slots_restored = spell_info["spell_slots_max"]

    save_character(db, character)
    journal_engine.add_entry("event", "Short Rest", f"Recovered {actual} HP.", ["rest"])
    save_journal(db, journal_engine)

    msg = f"Recovered {actual} HP"
    if slots_restored:
        msg += f" and {slots_restored} spell slot{'s' if slots_restored != 1 else ''}"
    asyncio.create_task(push_notification("Short Rest", msg, "info"))
    return {"hp_restored": actual, "hp": character["hp"], "max_hp": character["max_hp"], "slots_restored": slots_restored}


@app.post("/api/rest/long")
async def long_rest():
    character = load_character(db)
    if not character:
        return {"error": "No active character"}

    old_hp = character.get("hp", 1)
    character["hp"] = character.get("max_hp", 10)
    hp_restored = character["hp"] - old_hp

    combat_engine.restore_spell_slots(character, full=True)
    spell_info = combat_engine.get_spell_info(character)

    # Clear any lingering combat status effects
    character["status_effects"] = []

    save_character(db, character)
    journal_engine.add_entry("event", "Long Rest", "Took a full rest. HP and spell slots fully restored.", ["rest"])
    save_journal(db, journal_engine)

    asyncio.create_task(push_notification("Long Rest", f"Fully restored. HP: {character['hp']}/{character['max_hp']}", "success"))
    return {
        "hp_restored": hp_restored,
        "hp": character["hp"],
        "max_hp": character["max_hp"],
        "spell_slots_restored": spell_info["spell_slots_max"],
    }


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
    """NM-2: Store exchange into any NPC namespace whose name appears in the response.
    All matching NPCs are ingested in parallel so multiple mentions don't serialize.
    """
    try:
        rows = state_manager._run_cypher(
            "MATCH (n {entity_type: 'npc'}) RETURN n.id AS id, n.name AS name LIMIT 100"
        )
        combined = (player_text + " " + dm_text).lower()
        tasks = [
            ingest_npc_exchange(row["id"], player_text, dm_text, _MGL_URL)
            for row in rows
            if row.get("name") and row["name"].lower() in combined and row.get("id")
        ]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
    except Exception:
        pass


def _build_rep_context() -> str:
    """RP-2: Build faction standings string for DM context."""
    try:
        reputations = get_all_reputations(neo_driver)
        return build_reputation_context(reputations)
    except Exception:
        return ""


def _build_play_state_context() -> str:
    """Summarize sidebar/mechanic state that should affect the next DM response."""
    sections = ["VISIBLE GAME STATE:"]
    sections.append(f"Current location: {nav_engine.player_location}")

    equipped = [
        f"{slot}: {item.name}"
        for slot, item in inventory_engine.equipped.items()
        if item
    ]
    if equipped:
        sections.append("Equipped items: " + "; ".join(equipped))

    active_quests = []
    try:
        rows = state_manager._run_cypher(
            "MATCH (n {entity_type: 'quest_opportunity'}) WHERE n.status <> 'complete' "
            "RETURN n.name AS name, n.what_needed AS what_needed, n.why_matters AS why_matters "
            "ORDER BY n.priority DESC LIMIT 5"
        )
        for row in rows:
            active_quests.append(
                f"- {row.get('name', 'Quest')}: {row.get('what_needed') or row.get('why_matters') or 'unresolved'}"
            )
    except Exception:
        active_quests = []
    if active_quests:
        sections.append("Active quests:\n" + "\n".join(active_quests))

    decisions = journal_engine.decisions[-5:] if getattr(journal_engine, "decisions", None) else []
    if decisions:
        decision_lines = [
            f"- {d.get('situation', 'Decision')}: {d.get('choice_made', '')}"
            for d in decisions
        ]
        sections.append("Recent player decisions:\n" + "\n".join(decision_lines))

    events = load_mechanic_events(db)[-8:]
    if events:
        event_lines = [
            f"- {event.get('title', event.get('type', 'Event'))}: {event.get('summary', '')}"
            for event in events
        ]
        sections.append("Recent mechanical events:\n" + "\n".join(event_lines))

    return "\n".join(sections)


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
        record_mechanic_event(
            db,
            "faction_shift",
            f"Reputation {change_word}: {result['name']}",
            f"{result['name']} {change_word} by {req.delta:+d}; new standing {result['reputation']}/100.",
            {"faction_id": req.faction_id, "delta": req.delta, "reason": req.reason, "result": result},
        )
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


from api.v2_routes import build_v2_router

app.include_router(router, prefix="/api")
app.include_router(build_v2_router(db=db, llm_router=llm_router, inventory_engine=inventory_engine))

# Serve built React frontend — only mounts if the dist folder exists
_DIST = Path(__file__).parent.parent.parent / "client" / "dist"
if _DIST.exists():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="frontend")
