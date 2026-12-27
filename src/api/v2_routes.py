"""Modular v2 API routes: custom RuleSets, streaming DM Pipeline v2, clocks, undo, speech, export."""

from __future__ import annotations

import json
import os
import random
import uuid
from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from core.ai_clients import DecisionClient, EmbeddingClient, RerankClient
from core.campaign_state import (
    DynamicClock,
    build_unified_snapshot,
    load_clocks,
    pop_undo_snapshot,
    push_undo_snapshot,
    save_clocks,
)
from core.character_creator import (
    PlayerCharacter,
    generate_character_from_concept,
    load_catalog_archetypes,
)
from core.database import ConversationLog, add_chat_message, get_recent_history
from core.dm_pipeline_v2 import DMPipelineV2, REPLY_MODE_HINTS
from core.lorebook import (
    LoreEntry,
    load_lore_entries,
    parse_lorebook_import,
    recall_lore_semantically,
    save_lore_entries,
)
from core.memory.hub import CampaignMemoryHub
from core.memory.kg_viewer import get_kg_stats, render_kg_pyvis_html
from core.memory.three_state import evaluate_turn_admission
from core.game_persistence import (
    _load,
    _upsert,
    load_character,
    load_mechanic_events,
    record_mechanic_event,
    save_character,
)
from core.gameplay_actions import (
    Merchant,
    execute_purchase,
    execute_sale,
    load_merchants,
    resolve_encounter,
    save_merchants,
)
from core.living_world import (
    WorldSimulationState,
    advance_world_time,
    apply_faction_intervention,
    build_grounded_narration_context,
    load_living_world,
    save_living_world,
)
from core.player_view import (
    DiscoveryState,
    PlayerJournalEntry,
    append_journal_entry,
    build_player_state_view,
    get_reachable_destinations,
    load_discovery,
    load_player_journal,
    record_discovery,
    route_key,
    save_discovery,
    save_player_journal,
)
from core.ruleset import (
    PRESET_RULESETS,
    RuleSet,
    apply_rule_patch,
    get_preset_ruleset,
    roll_check,
)
from core.session_store import (
    CampaignLockRegistry,
    PendingCheck,
    SAVE_SCHEMA_VERSION,
    TurnRecord,
    append_session_message,
    bump_revision,
    create_pending_check,
    enqueue_projection,
    ensure_session_record,
    find_turn,
    get_active_session,
    list_sessions,
    load_pending_checks,
    load_projection_queue,
    load_session_messages,
    load_turn_log,
    normalize_id,
    replace_session_messages,
    reset_session_state,
    save_pending_checks,
    save_projection_queue,
    scoped_get,
    scoped_set,
    set_active_session,
    slug_id,
    upsert_turn_record,
)
from core.speech import SpeechService
from core.story_director import (
    advance_director_plan,
    compact_old_episodes,
    director_notes_to_edges,
    format_director_notes_for_prompt,
    format_scratchpad_for_prompt,
    generate_world_blueprint,
    load_director_notes,
    save_director_notes,
    should_replan_director,
)
from core.world_generator import generate_full_world

_RULESET_KEY = "active_ruleset"


class ProposePatchBody(BaseModel):
    request: str


class RollBody(BaseModel):
    label: str = "Check"
    modifier: int = 0
    dc: int | None = None
    advantage: str | None = None


class TickBody(BaseModel):
    amount: int = 1


class StreamTurnBody(BaseModel):
    message: str
    player_id: str = "player_1"
    turn_id: str | None = None
    expected_revision: int | None = None
    check_id: str | None = None
    roll_check: bool = False
    auto_roll: bool = False
    modifier: int = 0
    dc: int | None = None
    advantage: str | None = None
    roll_result: dict[str, Any] | None = None
    memory_snippets: list[str] = []


class ResolveCheckBody(BaseModel):
    manual_rolls: list[int] | None = None
    auto_roll: bool = False


class SessionCreateBody(BaseModel):
    campaign_id: str
    world_id: str = "default"
    label: str = ""
    switch: bool = True


class SessionSwitchBody(BaseModel):
    campaign_id: str
    world_id: str = "default"


class SessionZeroBody(BaseModel):
    world_idea: str
    style: str = "balanced adventure"


class GenerateCharacterBody(BaseModel):
    concept: str
    name_hint: str = ""
    save: bool = True


class SaveSlotBody(BaseModel):
    name: str = "Quick Save"
    slot_id: str | None = None


class ResetCampaignBody(BaseModel):
    clear_lore: bool = True
    clear_character: bool = False


class GenerateWorldBody(BaseModel):
    concept: str
    style: str = ""
    world_id: str | None = None
    adopt_world: bool = False
    apply_ruleset: bool = True


class StartStoryBody(BaseModel):
    world_idea: str = ""
    player_id: str = "player_1"
    new_run: bool = False


class DiscoverBody(BaseModel):
    kind: str
    key: str
    label: str = ""
    source: str = "event"
    event_id: str = ""
    turn_id: str = ""
    journal_note: str = ""


class TravelBody(BaseModel):
    destination: str
    expected_revision: int | None = None


class AddItemBody(BaseModel):
    id: str | None = None
    name: str
    item_category: str = "utility"
    weight: float = 1.0
    rarity: str = "Common"
    slot: str | None = None
    stat_modifiers: dict[str, int] = {}
    damage_dice: str = "1d6"


class EquipBody(BaseModel):
    item_id: str
    slot: str


class UnequipBody(BaseModel):
    item_id: str


class JournalEntryBody(BaseModel):
    entry_id: str | None = None
    event_id: str = ""
    category: str = "note"
    title: str
    detail: str = ""


class WaitTimeBody(BaseModel):
    minutes: int = 30
    action_id: str | None = None
    max_actors_per_tick: int = 8
    max_events_per_tick: int = 12


class FactionInterveneBody(BaseModel):
    standing_delta: int = 0
    resource_delta: int = 0
    disrupt_operation: bool = False


class TradeBuyBody(BaseModel):
    merchant_id: str
    item_id: str
    action_id: str | None = None


class TradeSellBody(BaseModel):
    merchant_id: str
    item_id: str
    price: int


class RestBody(BaseModel):
    kind: str = "short"  # short (60m, +5 HP) | long (480m, full HP)
    action_id: str | None = None


class EncounterResolveBody(BaseModel):
    encounter_id: str
    mode: str = "narrative"  # narrative | structured
    outcome: str = "victory"  # victory | flee | defeat
    xp_reward: int = 50
    gold_reward: int = 0
    damage_on_fail: int = 5


class GenesisRunBody(BaseModel):
    concept: str
    style: str = ""
    seed: int = 2026
    profile: str = "standard"
    campaign_id: str | None = None
    world_id: str | None = None
    compile: bool = True
    activate: bool = False
    allow_overwrite: bool = False


class StarterAdventureBody(BaseModel):
    starter_id: str
    campaign_id: str
    request_id: str
    hero_name: str = "Rowan Vale"


class SceneInteractionBody(BaseModel):
    campaign_id: str
    world_id: str
    entity_id: str
    action: str
    action_id: str
    expected_revision: int


class PreplayHistoryBody(BaseModel):
    epochs: int = 3
    seed: int | None = None


class MaterializeBody(BaseModel):
    location_id: str


class TtsRequest(BaseModel):
    text: str
    voice_id: str | None = None
    model_id: str | None = None
    emotion: str | None = None
    cues: list[str] | None = None


def _check_invite_token(request: Request) -> None:
    """Lightweight single-token guard ONLY when DND_INVITE_TOKEN is configured (public tunnel)."""
    required = os.getenv("DND_INVITE_TOKEN", "").strip()
    if not required:
        return
    provided = (
        request.headers.get("x-dnd-token")
        or request.query_params.get("token")
        or ""
    ).strip()
    if provided != required:
        raise HTTPException(status_code=401, detail="Invalid or missing invite token.")


def _check_diagnostics_access(request: Request) -> None:
    """Allow direct localhost without a token; require invite token for any remote/tunneled request."""
    has_proxy_header = any(
        request.headers.get(h)
        for h in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip")
    )
    host = request.client.host if request.client else ""
    if host in ("127.0.0.1", "::1") and not has_proxy_header:
        return
    _check_invite_token(request)


def build_v2_router(
    *,
    db,
    llm_router,
    inventory_engine,
    memory_hub: CampaignMemoryHub | None = None,
    pipeline: DMPipelineV2 | None = None,
    speech: SpeechService | None = None,
    campaign_id: str | None = None,
    world_id: str | None = None,
    data_root: str | os.PathLike[str] | None = None,
    qdrant_url: str | None = None,
    qdrant_store: Any = None,
    use_memory_only: bool = False,
) -> APIRouter:
    router = APIRouter(prefix="/api/v2", tags=["v2"])
    pipeline = pipeline if pipeline is not None else DMPipelineV2(
        llm_router=llm_router,
        decision_client=DecisionClient(),
        embed_client=EmbeddingClient(),
        rerank_client=RerankClient(),
    )
    speech = speech if speech is not None else SpeechService()
    default_campaign_id = slug_id(campaign_id or os.getenv("DND_CAMPAIGN_ID", "default"))
    default_world_id = slug_id(world_id or os.getenv("DND_WORLD_ID", "default"))
    if memory_hub is None:
        memory_hub = CampaignMemoryHub(
            default_campaign_id,
            data_root=data_root,
            qdrant_url=qdrant_url,
            qdrant_store=qdrant_store,
            use_memory_only=use_memory_only,
        )
    _lock_registry = CampaignLockRegistry()
    _initial_session = get_active_session(db, default_campaign_id, default_world_id)
    _session_ctx: dict[str, Any] = {
        "campaign_id": _initial_session.campaign_id,
        "world_id": _initial_session.world_id,
        "scope": memory_hub.issue_campaign(_initial_session.world_id),
    }
    campaign_scope = _session_ctx["scope"]
    _catalog_cache: list[str] = []

    def _restore_scope_inventory(cid: str, wid: str, *, initial: bool = False) -> None:
        from core.mechanics.inventory import InventoryItem
        legacy = (cid, wid) == (default_campaign_id, default_world_id)
        raw = scoped_get(db, cid, wid, "inventory_items", None, legacy_fallback=legacy)
        if initial and legacy and raw is None:
            return
        items = [InventoryItem.model_validate(item) for item in raw or []]
        inventory_engine.items[:] = items
        for slot in inventory_engine.equipped:
            inventory_engine.equipped[slot] = None
        for item in items:
            if item.equipped and item.slot in inventory_engine.equipped:
                inventory_engine.equipped[item.slot] = item

    _restore_scope_inventory(_initial_session.campaign_id, _initial_session.world_id, initial=True)

    def _is_legacy_default() -> bool:
        return (
            _session_ctx["campaign_id"] == default_campaign_id
            and _session_ctx["world_id"] == default_world_id
        )

    def _active_scope():
        return _session_ctx["scope"]

    def _active_ids() -> tuple[str, str]:
        return _session_ctx["campaign_id"], _session_ctx["world_id"]

    def _switch_scope(new_campaign_id: str, new_world_id: str) -> None:
        cid = slug_id(new_campaign_id)
        wid = slug_id(new_world_id)
        _restore_scope_inventory(cid, wid)
        _session_ctx["campaign_id"] = cid
        _session_ctx["world_id"] = wid
        _session_ctx["scope"] = memory_hub.issue_campaign(wid)

    def _sget(key: str, default: Any = None) -> Any:
        cid, wid = _active_ids()
        return scoped_get(db, cid, wid, key, default, legacy_fallback=_is_legacy_default())

    def _sset(key: str, value: Any, *, commit: bool = True) -> None:
        cid, wid = _active_ids()
        scoped_set(db, cid, wid, key, value, commit=commit)

    def _get_session_rec():
        cid, wid = _active_ids()
        return ensure_session_record(db, cid, wid)

    def _load_scoped_character() -> dict[str, Any] | None:
        raw = _sget("active_character", None)
        if isinstance(raw, dict):
            char = dict(raw)
            char.setdefault("status_effects", [])
            char.setdefault("xp", 0)
            char.setdefault("spell_slots_remaining", {})
            char.setdefault("spell_slots_max", {})
            char.setdefault("skill_uses", {})
            return char
        return None

    def _save_scoped_character(char: dict[str, Any], *, commit: bool = True) -> None:
        _sset("active_character", char, commit=commit)
        if _is_legacy_default() and commit:
            save_character(db, char)

    def _load_scoped_clocks() -> list[DynamicClock]:
        raw = _sget("dynamic_clocks", []) or []
        return [DynamicClock.model_validate(item) for item in raw]

    def _save_scoped_clocks(clocks: list[DynamicClock], *, commit: bool = True) -> None:
        payload = [c.model_dump() for c in clocks]
        _sset("dynamic_clocks", payload, commit=commit)
        if _is_legacy_default() and commit:
            save_clocks(db, clocks)

    def _load_scoped_lore() -> list[LoreEntry]:
        raw = _sget("world_lorebook", []) or []
        out: list[LoreEntry] = []
        for item in raw:
            try:
                out.append(LoreEntry.model_validate(item))
            except Exception:
                continue
        return out

    def _save_scoped_lore(entries: list[LoreEntry], *, commit: bool = True) -> None:
        _sset("world_lorebook", [e.model_dump() for e in entries], commit=commit)
        if _is_legacy_default() and commit:
            save_lore_entries(db, entries)

    def _load_scoped_director():
        from core.story_director import DirectorNotes

        raw = _sget("dm_director_notes", None)
        if isinstance(raw, dict):
            try:
                return DirectorNotes.model_validate(raw)
            except Exception:
                return None
        return None

    def _save_scoped_director(notes, *, commit: bool = True) -> None:
        payload = notes.model_dump() if notes is not None else None
        _sset("dm_director_notes", payload, commit=commit)
        if _is_legacy_default() and notes is not None and commit:
            save_director_notes(db, notes)

    def _load_scoped_mechanic_events() -> list[dict[str, Any]]:
        raw = _sget("mechanic_events", []) or []
        return list(raw) if isinstance(raw, list) else []

    def _record_scoped_event(kind: str, title: str, detail: str, payload: dict[str, Any] | None = None, *, commit: bool = True) -> None:
        import time

        events = _load_scoped_mechanic_events()
        events.append({
            "id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
            "kind": kind,
            "title": title,
            "detail": detail,
            "payload": payload or {},
            "ts": int(time.time()),
        })
        _sset("mechanic_events", events[-100:], commit=commit)
        if _is_legacy_default() and commit:
            record_mechanic_event(db, kind, title, detail, payload or {})

    def _push_scoped_undo(label: str, snapshot: dict[str, Any], *, commit: bool = True) -> None:
        import copy
        import time

        log = list(_sget("turn_undo_log", []) or [])
        log.append({
            "id": uuid.uuid4().hex[:8],
            "ts": int(time.time()),
            "label": label,
            "state": copy.deepcopy(snapshot),
        })
        if len(log) > 20:
            log = log[-20:]
        _sset("turn_undo_log", log, commit=commit)

    def _pop_scoped_undo() -> dict[str, Any] | None:
        log = list(_sget("turn_undo_log", []) or [])
        if not log:
            return None
        entry = log.pop()
        _sset("turn_undo_log", log)
        return entry

    def _load_catalog_labels() -> list[str]:
        if _catalog_cache:
            return _catalog_cache
        try:
            from core.memory.hub import load_networkx_graph

            if not memory_hub.graph_path.exists():
                return []
            g = load_networkx_graph(memory_hub.graph_path)
            wanted = {"Monster", "Weapon", "Armor", "Item", "Magic"}
            for _nid, attrs in g.nodes(data=True):
                ntype = attrs.get("type")
                label = str(attrs.get("label") or "").strip()
                if ntype in wanted and label:
                    _catalog_cache.append(f"[Catalog/{ntype}] {label}")
        except Exception:
            return []
        return _catalog_cache

    def _get_ruleset() -> RuleSet:
        raw = _sget(_RULESET_KEY)
        if isinstance(raw, dict):
            try:
                return RuleSet.model_validate(raw)
            except Exception:
                pass
        return get_preset_ruleset("dnd_5e_lite")

    def _save_ruleset(rs: RuleSet) -> RuleSet:
        _sset(_RULESET_KEY, rs.model_dump())
        if _is_legacy_default():
            _upsert(db, _RULESET_KEY, rs.model_dump())
        return rs

    def _load_player() -> tuple[int, str]:
        return int(_sget("player_gold", 0) or 0), str(_sget("player_location", "Starting Area") or "Starting Area")

    def _snapshot(player_id: str = "player_1") -> str:
        char = _load_scoped_character()
        gold, loc = _load_player()
        equipped = {
            item.slot: item.name
            for item in inventory_engine.items
            if getattr(item, "equipped", False) and getattr(item, "slot", None)
        }
        return build_unified_snapshot(
            character=char,
            inventory={"gold": gold, "equipped": equipped},
            location=loc,
            clocks=_load_scoped_clocks(),
            mechanic_events=_load_scoped_mechanic_events(),
            player_id=player_id,
        )

    def _build_turn_undo_snapshot() -> dict[str, Any]:
        cid, wid = _active_ids()
        return {
            _RULESET_KEY: _get_ruleset().model_dump(),
            "active_character": _load_scoped_character(),
            "player_location": _sget("player_location", "Starting Area"),
            "player_gold": int(_sget("player_gold", 0) or 0),
            "dynamic_clocks": [c.model_dump() for c in _load_scoped_clocks()],
            "mechanic_events": _load_scoped_mechanic_events(),
            "dm_director_notes": _sget("dm_director_notes", None),
            "messages": load_session_messages(db, cid, wid, legacy_fallback=_is_legacy_default()),
            "revision": _get_session_rec().revision,
        }

    def _build_full_save_payload(*, name: str = "Export") -> dict[str, Any]:
        import time

        cid, wid = _active_ids()
        rec = _get_session_rec()
        char = _load_scoped_character()
        gold, loc = _load_player()
        messages = load_session_messages(db, cid, wid, legacy_fallback=_is_legacy_default())
        return {
            "schema_version": SAVE_SCHEMA_VERSION,
            "version": SAVE_SCHEMA_VERSION,
            "name": name,
            "ts": int(time.time()),
            "campaign_id": cid,
            "world_id": wid,
            "revision": rec.revision,
            "world_time": rec.world_time,
            "location": loc,
            "hp": char.get("hp") if isinstance(char, dict) else None,
            "max_hp": char.get("max_hp") if isinstance(char, dict) else None,
            "state": {
                _RULESET_KEY: _get_ruleset().model_dump(),
                "active_character": char,
                "player_location": loc,
                "player_gold": gold,
                "inventory_items": [i.model_dump() for i in inventory_engine.items],
                "dynamic_clocks": [c.model_dump() for c in _load_scoped_clocks()],
                "dm_director_notes": _sget("dm_director_notes", None),
                "world_lorebook": [e.model_dump() for e in _load_scoped_lore()],
                "mechanic_events": _load_scoped_mechanic_events(),
                "turn_log": [t.model_dump() for t in load_turn_log(db, cid, wid)],
                "discovery_state": load_discovery(db, cid, wid).model_dump(),
                "player_journal": [j.model_dump() for j in load_player_journal(db, cid, wid)],
                "living_world": load_living_world(db, cid, wid).model_dump(),
                "merchants": {k: v.model_dump() for k, v in load_merchants(db, cid, wid).items()},
                "resolved_encounters": list(_sget("resolved_encounters", []) or []),
                "starter_run": _sget("starter_run", None),
                "stoneglass_progress": _sget("stoneglass_progress", None),
                "world_blueprint": _sget("world_blueprint", None),
            },
            "messages": messages,
            "kg_checkpoint": {
                "campaign_ns": _active_scope().campaign_ns,
                "world_ns": _active_scope().world_ns,
                "graph_exists": memory_hub.graph_path.exists(),
                "revision": rec.revision,
                "index_rebuild_policy": "replay_turn_log_and_lorebook",
            },
        }

    def _restore_save_payload(payload: dict[str, Any]) -> None:
        version = int(payload.get("schema_version") or payload.get("version") or 1)
        if version > SAVE_SCHEMA_VERSION:
            raise HTTPException(
                status_code=400,
                detail=f"Incompatible save schema version {version}; max supported is {SAVE_SCHEMA_VERSION}.",
            )
        cid, wid = _active_ids()
        snap = payload.get("state") if isinstance(payload.get("state"), dict) else {}

        # Support both v2 canonical state dict and legacy v1 flat bundle
        ruleset_raw = snap.get(_RULESET_KEY) if _RULESET_KEY in snap else payload.get("ruleset")
        if isinstance(ruleset_raw, dict):
            _save_ruleset(RuleSet.model_validate(ruleset_raw))

        if "active_character" in snap:
            _sset("active_character", snap["active_character"])
        elif "character" in snap:
            _sset("active_character", snap["character"])
        elif "character" in payload:
            _sset("active_character", payload["character"])
        elif "active_character" in payload:
            _sset("active_character", payload["active_character"])

        if "player_location" in snap:
            _sset("player_location", snap["player_location"])
        elif isinstance(payload.get("player"), dict) and "location" in payload["player"]:
            _sset("player_location", payload["player"]["location"])

        if "player_gold" in snap:
            _sset("player_gold", int(snap["player_gold"] or 0))
        elif isinstance(payload.get("player"), dict) and "gold" in payload["player"]:
            _sset("player_gold", int(payload["player"]["gold"] or 0))

        if "dynamic_clocks" in snap:
            clocks_raw = snap["dynamic_clocks"] or []
            _save_scoped_clocks([DynamicClock.model_validate(c) for c in clocks_raw])
        elif "clocks" in payload:
            _save_scoped_clocks([DynamicClock.model_validate(c) for c in (payload["clocks"] or [])])

        if "dm_director_notes" in snap:
            _sset("dm_director_notes", snap["dm_director_notes"])
        if "world_lorebook" in snap:
            _sset("world_lorebook", snap["world_lorebook"] or [])
        if "mechanic_events" in snap:
            _sset("mechanic_events", snap["mechanic_events"] or [])
        if "turn_log" in snap:
            _sset("turn_log", snap["turn_log"] or [])
        if "discovery_state" in snap and isinstance(snap["discovery_state"], dict):
            save_discovery(db, cid, wid, DiscoveryState.model_validate(snap["discovery_state"]))
        if "player_journal" in snap:
            save_player_journal(
                db,
                cid,
                wid,
                [PlayerJournalEntry.model_validate(j) for j in (snap["player_journal"] or [])],
            )
        if "living_world" in snap and isinstance(snap["living_world"], dict):
            save_living_world(db, cid, wid, WorldSimulationState.model_validate(snap["living_world"]))
        if "merchants" in snap and isinstance(snap["merchants"], dict):
            save_merchants(db, cid, wid, {k: Merchant.model_validate(v) for k, v in snap["merchants"].items()})
        if "resolved_encounters" in snap:
            _sset("resolved_encounters", list(snap["resolved_encounters"] or []))
        for key in ("starter_run", "stoneglass_progress", "world_blueprint"):
            if key in snap:
                _sset(key, snap[key])
        if "inventory_items" in snap or "inventory" in payload:
            from core.mechanics.inventory import InventoryItem

            raw_items = snap.get("inventory_items") if "inventory_items" in snap else (payload.get("inventory") or [])
            inventory_engine.items.clear()
            for slot_name in list(inventory_engine.equipped.keys()):
                inventory_engine.equipped[slot_name] = None
            for item_dict in raw_items or []:
                item = InventoryItem(**item_dict)
                inventory_engine.items.append(item)
                if item.equipped and item.slot and item.slot in inventory_engine.equipped:
                    inventory_engine.equipped[item.slot] = item
            _sset("inventory_items", [i.model_dump() for i in inventory_engine.items])

        if "messages" in payload:
            replace_session_messages(
                db,
                cid,
                wid,
                list(payload.get("messages") or []),
                sync_legacy=_is_legacy_default(),
            )

        # Bump revision on restore so any pre-restore vectors/requests are visibly stale
        bump_revision(db, cid, wid, commit=True)

    async def _run_governance_after_commit(
        *,
        event_id: str,
        kind: str,
        title: str,
        detail: str = "",
        location: str = "",
        affected_entities: list[str] | None = None,
        source: str = "gameplay_api",
        discoverable: bool = True,
    ) -> dict[str, Any]:
        """Dispatch a committed gameplay event through the switch-gated governance runtime.

        Returns ONLY a player-safe summary (no private agent diagnostics, intentions, or errors).
        """
        import time
        from core.diagnostics import trace_store
        from core.governance.integration import NoesisGovernanceRuntime, load_switches
        from core.living_world import WorldEvent

        t0 = time.monotonic()
        cid, wid = _active_ids()
        switches = load_switches(db, cid, wid)
        if switches.mode == "disabled":
            return {"enabled": False, "mode": "disabled", "revision": _get_session_rec().revision}
        tid = trace_store.start_trace(
            kind=source,
            label=f"{source}: {title[:60]}",
            campaign_id=cid,
            world_id=wid,
            metadata={"event_id": event_id, "event_kind": kind, "location": location, "mode": switches.mode},
        )
        lw = load_living_world(db, cid, wid)
        ev = WorldEvent(
            event_id=event_id,
            due_time=lw.world_time,
            kind=kind,  # type: ignore[arg-type]
            title=title,
            detail=detail,
            location=location,
            affected_entities=list(affected_entities or []),
            source=source,
            status="resolved",
            resolved_at=lw.world_time,
            discoverable=discoverable,
        )
        rt = NoesisGovernanceRuntime(
            switches=switches,
            memory_scope=_active_scope(),
            llm_router=getattr(pipeline, "router", None),
        )
        try:
            full_result = await rt.dispatch_committed_event_async(db, cid, wid, ev, world_time=lw.world_time)
            dur_ms = (time.monotonic() - t0) * 1000.0
            trace_store.pin(
                tid,
                "governance_dispatch",
                status="warning" if full_result.get("proposals_rejected") else "ok",
                duration_ms=dur_ms,
                detail={
                    "mode": full_result.get("mode"),
                    "enqueued": full_result.get("enqueued"),
                    "selected": full_result.get("selected"),
                    "deferred": full_result.get("deferred"),
                    "proposals_committed": full_result.get("proposals_committed"),
                    "domain_proposals_committed": full_result.get("domain_proposals_committed"),
                    "actor_proposals_committed": full_result.get("actor_proposals_committed"),
                    "proposals_rejected": full_result.get("proposals_rejected"),
                    "rejected": full_result.get("rejected"),
                    "shadow_logged": full_result.get("shadow_logged"),
                    "actor_decisions": full_result.get("actor_decisions"),
                    "projected": full_result.get("projected"),
                    "revision": full_result.get("revision"),
                },
            )
            trace_store.finish_trace(tid, status="ok", metadata={"revision": full_result.get("revision")})
            return rt.public_summary(full_result, revision=_get_session_rec().revision)
        except Exception as exc:
            dur_ms = (time.monotonic() - t0) * 1000.0
            trace_store.pin(
                tid,
                "governance_dispatch",
                status="failed",
                duration_ms=dur_ms,
                reason=f"{type(exc).__name__}: {exc}",
            )
            trace_store.finish_trace(tid, status="failed", error=f"{type(exc).__name__}: {exc}")
            raise

    # ── Sessions / Campaign & World Identity (DND-002) ───────────────────────

    @router.get("/sessions")
    async def get_sessions():
        cid, wid = _active_ids()
        active = _get_session_rec()
        return {
            "active": active.model_dump(),
            "sessions": [s.model_dump() for s in list_sessions(db)],
            "campaign_id": cid,
            "world_id": wid,
        }

    @router.post("/sessions")
    async def create_session(body: SessionCreateBody, request: Request):
        _check_invite_token(request)
        try:
            cid = normalize_id(body.campaign_id, field_name="campaign_id")
            wid = normalize_id(body.world_id, field_name="world_id")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        rec = ensure_session_record(db, cid, wid, label=body.label)
        if body.switch:
            rec = set_active_session(db, cid, wid, label=body.label)
            _switch_scope(cid, wid)
        return {"session": rec.model_dump(), "active": body.switch}

    @router.post("/sessions/switch")
    async def switch_session(body: SessionSwitchBody, request: Request):
        _check_invite_token(request)
        try:
            cid = normalize_id(body.campaign_id, field_name="campaign_id")
            wid = normalize_id(body.world_id, field_name="world_id")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        prev = _get_session_rec()
        rec = set_active_session(db, cid, wid, prev_session=prev)
        _switch_scope(cid, wid)
        char = _load_scoped_character()
        _, loc = _load_player()
        return {
            "active": rec.model_dump(),
            "location": loc,
            "character": char,
            "clocks": [c.model_dump() for c in _load_scoped_clocks() if not c.hidden],
        }

    @router.post("/sessions/resume")
    async def resume_session(body: SessionSwitchBody, request: Request):
        _check_invite_token(request)
        try:
            cid = normalize_id(body.campaign_id, field_name="campaign_id")
            wid = normalize_id(body.world_id, field_name="world_id")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        rec = set_active_session(db, cid, wid)
        _switch_scope(cid, wid)
        # Resume never heals a dead character or appends starter clocks
        char = _load_scoped_character()
        _, loc = _load_player()
        return {
            "active": rec.model_dump(),
            "location": loc,
            "character": char,
            "clocks": [c.model_dump() for c in _load_scoped_clocks() if not c.hidden],
            "resumed": True,
        }

    # ── RuleSets ─────────────────────────────────────────────────────────────

    def _menu_session(rec):
        from core.starter_adventures import starter_by_id
        cid, wid = rec.campaign_id, rec.world_id
        legacy = (cid, wid) == (default_campaign_id, default_world_id)
        def read(key, default=None):
            return scoped_get(db, cid, wid, key, default, legacy_fallback=legacy)
        bp = read("world_blueprint", {}) or {}
        run = read("starter_run", {}) or {}
        if bp.get("metadata", {}).get("starter_id") and not run.get("initialized"):
            return None
        char = read("active_character", {}) or {}
        location = read("player_location", "")
        if not (bp or char or read("dm_director_notes") or load_session_messages(db, cid, wid, limit=1, legacy_fallback=legacy)):
            return None
        starter = starter_by_id(run.get("starter_id", "")) or {}
        return {"campaign_id": cid, "world_id": wid, "name": starter.get("name", bp.get("name", rec.label)),
                "location": location, "hero_name": char.get("name", ""), "starter_id": run.get("starter_id"),
                "genre": starter.get("genre", "Custom world"), "revision": rec.revision, "updated_at": rec.updated_at}

    @router.get("/adventures/menu")
    async def adventure_menu(request: Request):
        from core.starter_adventures import STARTERS
        _check_invite_token(request)
        sessions = [entry for rec in list_sessions(db) if (entry := _menu_session(rec)) is not None]
        cid, wid = _active_ids()
        return {"starters": STARTERS, "sessions": sessions, "active_campaign_id": cid,
                "active": next((s for s in sessions if (s["campaign_id"], s["world_id"]) == (cid, wid)), None)}

    @router.post("/adventures/resume")
    async def adventure_resume(body: SessionSwitchBody, request: Request):
        _check_invite_token(request)
        rec = next((s for s in list_sessions(db) if (s.campaign_id, s.world_id) == (body.campaign_id, body.world_id)), None)
        if rec is None or _menu_session(rec) is None:
            raise HTTPException(status_code=404, detail="Adventure not found")
        rec = set_active_session(db, rec.campaign_id, rec.world_id)
        _switch_scope(rec.campaign_id, rec.world_id)
        return {"session": _menu_session(rec)}

    @router.post("/adventures/start")
    async def adventure_start(body: StarterAdventureBody, request: Request):
        from core.starter_adventures import starter_by_id, open_road_blueprint
        from core.world_compiler import compile_blueprint_to_session
        from core.mechanics.inventory import InventoryItem
        _check_invite_token(request)
        starter = starter_by_id(body.starter_id)
        if not starter or not starter["available"]:
            raise HTTPException(status_code=400, detail="This starter is not playable yet")
        cid = _active_ids()[0]
        if body.campaign_id != cid:
            raise HTTPException(status_code=409, detail="Campaign changed; reopen the main menu")
        try:
            rid = uuid.UUID(body.request_id).hex
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid request ID") from exc
        name = body.hero_name.strip()
        if not 1 <= len(name) <= 80:
            raise HTTPException(status_code=400, detail="Hero name must be 1–80 characters")
        wid = f"open-road-{rid}"
        bp = scoped_get(db, cid, wid, "world_blueprint", None)
        run = scoped_get(db, cid, wid, "starter_run", None)
        if bp and bp.get("metadata", {}).get("starter_request_id") != rid:
            raise HTTPException(status_code=409, detail="World ID is already in use")
        created = not bool(run and run.get("initialized"))
        if created:
            if bp is None:
                if any((s.campaign_id, s.world_id) == (cid, wid) for s in list_sessions(db)):
                    raise HTTPException(status_code=409, detail="World ID is already in use")
                blueprint = open_road_blueprint(rid, wid)
                compile_blueprint_to_session(db, blueprint, campaign_id=cid, world_id=wid)
                bp = blueprint.model_dump()
            try:
                gear = [InventoryItem(id=f"starter-{rid}-{t['template_id']}", name=t["name"], item_category=t["item_category"], weight=t["weight"], slot=t["slot"], equipped=bool(t["slot"]), stat_modifiers=t["stat_modifiers"], damage_dice=t["damage_dice"]) for t in bp["item_templates"] if t["name"] in ("Ashwood Spear", "Watch Cloak")]
                hero = PlayerCharacter(name=name, race="Human", character_class="Wanderer", background="Traveler", goal="Investigate the missing ships", hp=24, max_hp=24, attributes={"STR":12,"DEX":14,"CON":12,"INT":10,"WIS":12,"CHA":10}, equipment=[item.name for item in gear])
                scoped_set(db, cid, wid, "active_character", hero.model_dump(), commit=False)
                scoped_set(db, cid, wid, "inventory_items", [item.model_dump() for item in gear], commit=False)
                disc = load_discovery(db, cid, wid)
                record_discovery(disc, kind="npc", key="Mara Kell", label="Mara Kell", source="starter_prologue", event_id=rid)
                save_discovery(db, cid, wid, disc, commit=False)
                append_session_message(db, cid, wid, "assistant", starter["prologue"], commit=False)
                scoped_set(db, cid, wid, "starter_run", {"starter_id": body.starter_id, "request_id": rid, "initialized": True}, commit=False)
                bump_revision(db, cid, wid, commit=True)
            except Exception:
                db.rollback()
                raise
        rec = set_active_session(db, cid, wid)
        _switch_scope(cid, wid)
        return {"session": _menu_session(rec), "created": created, "live_calls_used": 0}

    def _stoneglass_scene():
        from core.stoneglass import StoneglassProgress, scene_entities
        cid, wid = _active_ids()
        if (_sget("starter_run", {}) or {}).get("starter_id") != "open_road":
            return None
        gold, loc = _load_player()
        living = load_living_world(db, cid, wid)
        progress = StoneglassProgress.model_validate(_sget("stoneglass_progress", {}) or {})
        bp = _sget("world_blueprint", {}) or {}
        char = _load_scoped_character() or {}
        merchants = load_merchants(db, cid, wid)
        quest = next((q for q in living.quest_records if q.title == "The Missing Ships"), None)
        description = next((l.get("description", "") for l in bp.get("locations", []) if l["name"] == loc), "")
        entities = scene_entities(loc, progress, living, bp, merchants, bool(char.get("dead")))
        registry = artwork.load_registry(db, cid, wid)
        profiles = {p.key: p for p in _art_profiles()}
        for entity in entities:
            kind = "npc" if entity["kind"] == "merchant" else entity["kind"]
            profile = profiles.get(f"{kind}:{entity['id']}")
            if profile:
                digest = _art_digest(profile, registry)
                if digest:
                    entity["art_digest"] = digest
        return {"campaign_id": cid, "world_id": wid, "revision": _get_session_rec().revision,
                "location": loc, "description": description, "world_time": living.world_time, "gold": gold,
                "quest": {"title": quest.title, "status": quest.status} if quest else None,
                "entities": entities,
                "destinations": get_reachable_destinations(loc, load_discovery(db, cid, wid), _load_scoped_director())}

    @router.get("/scene/objects")
    async def scene_objects(request: Request):
        _check_invite_token(request)
        return {"scene": _stoneglass_scene()}

    @router.post("/scene/interact")
    async def scene_interact(body: SceneInteractionBody, request: Request):
        from core.stoneglass import StoneglassProgress, interact
        from core.living_world import WorldEvent
        _check_invite_token(request)
        cid, wid = _active_ids()
        if (body.campaign_id, body.world_id) != (cid, wid):
            raise HTTPException(status_code=409, detail="Adventure changed. Reload the scene.")
        try:
            action_id = uuid.UUID(body.action_id).hex
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid action ID") from exc
        async with _lock_registry.get(cid, wid):
            if (cid, wid) != _active_ids():
                raise HTTPException(status_code=409, detail="Adventure changed. Reload the scene.")
            scene = _stoneglass_scene()
            if scene is None:
                raise HTTPException(status_code=404, detail="This adventure has no local object scene.")
            progress = StoneglassProgress.model_validate(_sget("stoneglass_progress", {}) or {})
            receipt = progress.receipts.get(action_id)
            if receipt:
                if (receipt["entity_id"], receipt["action"]) != (body.entity_id, body.action):
                    raise HTTPException(status_code=409, detail="Action ID already used.")
                return {"scene": scene, "result": receipt["result"], "duplicate": True}
            if scene["revision"] != body.expected_revision:
                raise HTTPException(status_code=409, detail="The scene changed. Refresh and try again.")
            if any(check.status == "pending" and check.revision == scene["revision"] for check in load_pending_checks(db, cid, wid).values()):
                raise HTTPException(status_code=409, detail="Resolve the pending dice check first.")
            entity = next((e for e in scene["entities"] if e["id"] == body.entity_id), None)
            if entity is None:
                raise HTTPException(status_code=400, detail="That object is not here.")
            char = _load_scoped_character()
            if not char or char.get("dead"):
                raise HTTPException(status_code=400, detail="Your hero cannot act.")
            living = load_living_world(db, cid, wid)
            merchants = load_merchants(db, cid, wid)
            resolved = list(_sget("resolved_encounters", []) or [])
            gold, loc = _load_player()
            event_id = f"scene:{action_id}"
            try:
                outcome, gold = interact(entity=entity, action=body.action, progress=progress, living=living,
                    blueprint=_sget("world_blueprint", {}), character=char, inventory=inventory_engine,
                    gold=gold, merchants=merchants, resolved_ids=resolved, event_id=event_id)
                clocks = _load_scoped_clocks()
                advance_world_time(living, minutes=outcome.minutes, action_id=event_id, clocks=clocks)
                living.resolved_events.append(WorldEvent(event_id=event_id, title=outcome.title, detail=outcome.text,
                    kind="player_action", location=loc, affected_entities=[entity["id"]], source="scene_interaction",
                    status="resolved", due_time=living.world_time, resolved_at=living.world_time))
                disc = load_discovery(db, cid, wid)
                if entity["kind"] == "npc":
                    actor = next(a for a in living.npc_actors if a.npc_id == entity["id"])
                    record_discovery(disc, kind="npc", key=actor.name, label=actor.name, source="scene", event_id=event_id)
                    if actor.faction:
                        record_discovery(disc, kind="faction", key=actor.faction, label=actor.faction, source="scene", event_id=event_id)
                if entity["kind"] == "creature":
                    record_discovery(disc, kind="fact", key=f"creature:{entity['id']}", label=entity["title"], source="scene", event_id=event_id)
                if outcome.fact:
                    record_discovery(disc, kind="fact", key=outcome.fact[0], label=outcome.fact[1], source="scene", event_id=event_id)
                notes = _load_scoped_director()
                if notes:
                    for q in notes.quests:
                        current = next((t for t in living.quest_records if t.title == q.title), None)
                        if current:
                            q.status = current.status
                    for f in notes.factions:
                        current = next((t for t in living.faction_states if t.name == f.name), None)
                        if current:
                            f.standing = current.standing
                    _save_scoped_director(notes, commit=False)
                result = {"title": outcome.title, "text": outcome.text, "roll": outcome.roll}
                progress.receipts[action_id] = {"entity_id": body.entity_id, "action": body.action, "result": result}
                _sset("stoneglass_progress", progress.model_dump(), commit=False)
                _save_scoped_character(char, commit=False)
                _sset("player_gold", gold, commit=False)
                _sset("inventory_items", [i.model_dump() for i in inventory_engine.items], commit=False)
                _sset("resolved_encounters", resolved, commit=False)
                save_merchants(db, cid, wid, merchants, commit=False)
                save_living_world(db, cid, wid, living, commit=False)
                save_discovery(db, cid, wid, disc, commit=False)
                _save_scoped_clocks(clocks, commit=False)
                append_journal_entry(db, cid, wid, PlayerJournalEntry(event_id=event_id, category=outcome.category,
                    title=outcome.title, detail=outcome.text), commit=False)
                append_session_message(db, cid, wid, "user", next(a["label"] for a in entity["actions"] if a["id"] == body.action) + f" — {entity['title']}", commit=False)
                append_session_message(db, cid, wid, "assistant", outcome.text + (f"\n\n{outcome.roll}" if outcome.roll else ""), commit=False)
                bump_revision(db, cid, wid, commit=True)
            except ValueError as exc:
                db.rollback()
                _restore_scope_inventory(cid, wid)
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except Exception:
                db.rollback()
                _restore_scope_inventory(cid, wid)
                raise
            gov_summary = await _run_governance_after_commit(
                event_id=event_id,
                kind="player_action",
                title=outcome.title,
                detail=outcome.text[:240],
                location=loc,
                affected_entities=[entity["id"]],
                source="scene_interaction",
                discoverable=True,
            )
            return {"scene": _stoneglass_scene(), "result": result, "duplicate": False, "revision": gov_summary["revision"], "governance": gov_summary}

    @router.get("/rulesets/presets")
    async def list_presets():
        return {"presets": [rs.model_dump() for rs in PRESET_RULESETS.values()]}

    @router.get("/ruleset")
    async def get_active_ruleset():
        return _get_ruleset().model_dump()

    @router.put("/ruleset")
    async def set_active_ruleset(body: dict[str, Any], request: Request):
        _check_invite_token(request)
        if "preset_id" in body and len(body) == 1:
            rs = get_preset_ruleset(str(body["preset_id"]))
        else:
            rs = RuleSet.model_validate(body)
        _save_ruleset(rs)
        return rs.model_dump()

    @router.post("/ruleset/patch")
    async def patch_active_ruleset(body: dict[str, Any], request: Request):
        _check_invite_token(request)
        current = _get_ruleset()
        _push_scoped_undo("RuleSet change", _build_turn_undo_snapshot())
        updated = apply_rule_patch(current, body)
        _save_ruleset(updated)
        _record_scoped_event("rule_change", f"Rules Updated: {updated.name}", f"Core: {updated.core_roll}, stakes: {updated.stakes}", body)
        return updated.model_dump()

    @router.post("/ruleset/propose")
    async def propose_ruleset_patch(body: ProposePatchBody, request: Request):
        _check_invite_token(request)
        current = _get_ruleset()
        patch = await pipeline.propose_rule_patch(body.request, current)
        preview = apply_rule_patch(current, patch)
        return {"patch": patch, "preview": preview.model_dump()}

    # ── Server-Side Dice / Check Resolver (standalone, separate from turns) ──

    @router.post("/roll")
    async def perform_roll(body: RollBody, request: Request):
        _check_invite_token(request)
        adv = body.advantage if body.advantage in ("advantage", "disadvantage") else None
        outcome = roll_check(_get_ruleset(), modifier=body.modifier, dc=body.dc, advantage=adv)
        _record_scoped_event("dice_roll", body.label, outcome.summary, outcome.model_dump())
        return outcome.model_dump()

    # ── Server-Owned Pending Checks (DND-004) ────────────────────────────────

    @router.get("/checks")
    async def list_pending_checks():
        cid, wid = _active_ids()
        checks = load_pending_checks(db, cid, wid)
        return {"checks": [c.model_dump() for c in checks.values() if c.status == "pending"]}

    @router.post("/checks/{check_id}/resolve")
    async def resolve_pending_check(check_id: str, body: ResolveCheckBody, request: Request):
        import time

        _check_invite_token(request)
        cid, wid = _active_ids()
        checks = load_pending_checks(db, cid, wid)
        check = checks.get(check_id)
        if check is None:
            raise HTTPException(status_code=404, detail=f"Pending check '{check_id}' not found.")
        if check.campaign_id != cid or check.world_id != wid:
            raise HTTPException(status_code=409, detail="Pending check does not belong to the active campaign/world.")
        if check.status == "resolved":
            raise HTTPException(status_code=409, detail=f"Pending check '{check_id}' was already resolved.")
        now = int(time.time())
        if check.expires_at < now:
            check.status = "expired"
            checks[check_id] = check
            save_pending_checks(db, cid, wid, checks)
            raise HTTPException(status_code=410, detail=f"Pending check '{check_id}' has expired.")

        rs = _get_ruleset()
        if rs.id != check.ruleset_id:
            raise HTTPException(
                status_code=409,
                detail=f"Ruleset changed from '{check.ruleset_id}' to '{rs.id}' while check was pending.",
            )

        if body.manual_rolls is not None:
            # Validate manual die rolls against the ruleset's core_roll specification
            expected_spec = {
                "d20": (1, 20),
                "2d6": (2, 6),
                "d100": (1, 100),
                "d6_pool": (max(1, len(body.manual_rolls)), 6),
            }
            if rs.core_roll == "diceless":
                raise HTTPException(status_code=400, detail="Manual rolls are not used in a diceless ruleset.")
            n_dice, sides = expected_spec.get(rs.core_roll, (1, 20))
            if rs.core_roll == "d20" and check.advantage in ("advantage", "disadvantage"):
                n_dice = 2
            if len(body.manual_rolls) != n_dice or any(
                not isinstance(v, int) or v < 1 or v > sides for v in body.manual_rolls
            ):
                raise HTTPException(
                    status_code=400,
                    detail=f"Manual rolls must provide {n_dice} integer(s) in range 1..{sides} for {rs.core_roll}.",
                )
            # Build RollOutcome using the exact same ruleset logic
            rolls = list(body.manual_rolls)
            if rs.core_roll == "d20" and check.advantage == "advantage":
                chosen = max(rolls)
            elif rs.core_roll == "d20" and check.advantage == "disadvantage":
                chosen = min(rolls)
            elif rs.core_roll == "2d6":
                chosen = sum(rolls)
            elif rs.core_roll == "d6_pool":
                chosen = sum(1 for r in rolls if r >= 5)
            else:
                chosen = rolls[0]
            total = chosen + check.modifier
            outcome_label = "neutral"
            if rs.core_roll == "d20":
                if chosen == 20:
                    outcome_label = "critical_success"
                elif chosen == 1:
                    outcome_label = "critical_failure"
                elif check.dc is not None:
                    outcome_label = "success" if total >= check.dc else "failure"
            elif rs.core_roll == "2d6":
                if total >= 10:
                    outcome_label = "success"
                elif total >= 7:
                    outcome_label = "partial"
                else:
                    outcome_label = "failure"
            elif check.dc is not None:
                if rs.core_roll == "d100":
                    outcome_label = "success" if total <= check.dc else "failure"
                else:
                    outcome_label = "success" if total >= check.dc else "failure"
            dc_part = f" vs DC {check.dc}" if check.dc is not None else ""
            summary = f"{rs.core_roll} {rolls} + {check.modifier} = {total}{dc_part} → {outcome_label.replace('_', ' ')}"
            from core.ruleset import RollOutcome

            outcome = RollOutcome(
                system=rs.core_roll,
                rolls=rolls,
                chosen=chosen,
                modifier=check.modifier,
                total=total,
                dc=check.dc,
                outcome=outcome_label,
                summary=summary,
            )
        else:
            outcome = roll_check(rs, modifier=check.modifier, dc=check.dc, advantage=check.advantage)

        check.status = "resolved"
        check.outcome = outcome.model_dump()
        check.resolved_at = now
        checks[check_id] = check
        save_pending_checks(db, cid, wid, checks)
        _record_scoped_event("dice_roll", check.label, outcome.summary, {"check_id": check_id, **outcome.model_dump()})
        return {"check": check.model_dump(), "outcome": outcome.model_dump()}

    # ── Character Creation ───────────────────────────────────────────────────

    @router.get("/character")
    async def get_character():
        char = _load_scoped_character()
        return {"character": char}

    @router.get("/character/archetypes")
    async def list_character_archetypes():
        return {"archetypes": load_catalog_archetypes(memory_hub.graph_path)}

    @router.post("/character")
    async def save_player_character(char: PlayerCharacter, request: Request):
        _check_invite_token(request)
        char.dead = char.hp <= 0
        _save_scoped_character(char.model_dump())
        scope = _active_scope()
        edges = char.to_kg_edges(world_id=scope.world_id)
        if edges:
            memory_hub.ingest_contract_edges(
                edges,
                export_namespaces=scope.visible_namespaces(),
            )
        return {"character": char.model_dump()}

    @router.post("/character/generate")
    async def generate_player_character(body: GenerateCharacterBody, request: Request):
        _check_invite_token(request)
        ruleset = _get_ruleset()
        char = await generate_character_from_concept(
            llm_router,
            concept=body.concept,
            ruleset=ruleset,
            name_hint=body.name_hint,
        )
        if body.save:
            _save_scoped_character(char.model_dump())
            scope = _active_scope()
            edges = char.to_kg_edges(world_id=scope.world_id)
            if edges:
                memory_hub.ingest_contract_edges(
                    edges,
                    export_namespaces=scope.visible_namespaces(),
                )
        return {"character": char.model_dump()}

    # ── Dynamic Clocks (hidden clocks omitted from player view — DND-007) ────

    @router.get("/clocks")
    async def list_clocks(request: Request, include_hidden: bool = False):
        if include_hidden:
            _check_invite_token(request)
        clocks = _load_scoped_clocks()
        if not include_hidden:
            clocks = [c for c in clocks if not c.hidden]
        return {"clocks": [c.model_dump() for c in clocks]}

    @router.post("/clocks")
    async def create_clock(clock: DynamicClock, request: Request):
        _check_invite_token(request)
        clocks = _load_scoped_clocks()
        clocks.append(clock)
        _save_scoped_clocks(clocks)
        return clock.model_dump()

    @router.post("/clocks/{clock_id}/tick")
    async def tick_clock(clock_id: str, body: TickBody, request: Request):
        _check_invite_token(request)
        clocks = _load_scoped_clocks()
        for c in clocks:
            if c.id == clock_id:
                just_triggered = c.tick(body.amount)
                _save_scoped_clocks(clocks)
                if just_triggered:
                    _record_scoped_event(
                        "clock_triggered",
                        f"Clock Filled: {c.label}",
                        c.consequence or f"{c.label} reached {c.filled}/{c.segments}.",
                        c.model_dump(),
                    )
                return {"clock": c.model_dump(), "triggered": just_triggered}
        raise HTTPException(status_code=404, detail=f"Clock {clock_id} not found.")

    @router.delete("/clocks/{clock_id}")
    async def delete_clock(clock_id: str, request: Request):
        _check_invite_token(request)
        clocks = [c for c in _load_scoped_clocks() if c.id != clock_id]
        _save_scoped_clocks(clocks)
        return {"ok": True}

    # ── Streaming DM Pipeline v2 ─────────────────────────────────────────────

    @router.post("/dm/turn/stream")
    async def dm_turn_stream(body: StreamTurnBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        scope = _active_scope()
        turn_id = (body.turn_id or f"TRN-{uuid.uuid4().hex[:10].upper()}").strip()

        # DND-004: reject forged client-supplied roll outcomes without server-owned check_id
        if body.roll_result is not None and not body.check_id:
            raise HTTPException(
                status_code=400,
                detail="Client-supplied roll_result is rejected; use server-owned pending check_id via /api/v2/checks/{check_id}/resolve.",
            )

        lock = _lock_registry.get(cid, wid)
        async with lock:
            rec = _get_session_rec()
            # DND-003: stale revision check
            if body.expected_revision is not None and body.expected_revision != rec.revision:
                raise HTTPException(
                    status_code=409,
                    detail=f"Stale campaign revision {body.expected_revision}; current revision is {rec.revision}.",
                )
            # DND-003: idempotent turn_id replay
            existing_turn = find_turn(db, cid, wid, turn_id)
            if existing_turn is not None and existing_turn.status == "committed":
                async def _replay_sse():
                    yield f"data: {json.dumps({'type': 'done', 'turn_id': turn_id, 'revision': existing_turn.revision, 'idempotent_replay': True, 'committed': True, 'text': existing_turn.dm_reply, 'location': existing_turn.location, 'clocks_ticked': existing_turn.clocks_ticked, 'hp': existing_turn.hp, 'max_hp': existing_turn.max_hp, 'damage_taken': existing_turn.damage_taken, 'player_dead': existing_turn.player_dead, 'admitted': existing_turn.admitted, 'indexed': existing_turn.indexed, 'projection_errors': existing_turn.projection_errors})}\n\n"
                return StreamingResponse(_replay_sse(), media_type="text/event-stream")

            ruleset = _get_ruleset()
            vitals = _load_scoped_character() or {"name": "Adventurer", "level": 1, "ac": 12}
            max_hp = int(vitals.get("max_hp") or 20)
            if vitals.get("hp") is None:
                vitals["max_hp"] = max_hp
                vitals["hp"] = max_hp
                vitals["dead"] = False
                _save_scoped_character(vitals)
            if vitals.get("dead") and ruleset.stakes != "plot_armor":
                raise HTTPException(status_code=409, detail="Character is dead. Click Start Story with new_run=true to begin a new run.")

            # Check if resuming a server-owned PendingCheck (DND-004)
            pending_check: PendingCheck | None = None
            roll_outcome = None
            if body.check_id:
                checks = load_pending_checks(db, cid, wid)
                pending_check = checks.get(body.check_id)
                if pending_check is None:
                    raise HTTPException(status_code=404, detail=f"Pending check '{body.check_id}' not found.")
                if pending_check.campaign_id != cid or pending_check.world_id != wid:
                    raise HTTPException(status_code=409, detail="Pending check belongs to a different campaign/world.")
                if pending_check.status != "resolved" or not pending_check.outcome:
                    raise HTTPException(status_code=409, detail=f"Pending check '{body.check_id}' is not resolved yet.")
                if pending_check.turn_id and pending_check.turn_id != turn_id:
                    turn_id = pending_check.turn_id
                from core.ruleset import RollOutcome
                roll_outcome = RollOutcome.model_validate(pending_check.outcome)
                intent = pending_check.intent
                scene_mood = "tense"
                rules_fit = True
                story_shifted = False
                reply_mode = "action_beat"
                assessment = {"difficulty": pending_check.difficulty, "advantage": pending_check.advantage, "needs_roll": True}
                should_roll = True
            else:
                assessment = await pipeline.assess_turn(body.message, genre=ruleset.genre)
                intent = assessment["intent"]
                scene_mood = assessment["scene_mood"]
                rules_fit = assessment.get("rules_fit", True)
                story_shifted = assessment.get("story_shifted", False)
                reply_mode = assessment.get("reply_mode", "calm_beat")
                should_roll = (
                    ruleset.core_roll != "diceless"
                    and (body.roll_check or (rules_fit and assessment["needs_roll"]))
                )

            # Stage character mutation — do NOT commit HP/damage until stream succeeds (DND-003)
            staged_vitals = dict(vitals)
            damage_taken = 0
            player_dead = False
            staged_events: list[tuple[str, str, str, dict[str, Any]]] = []
            if should_roll:
                adv = (
                    body.advantage
                    if body.advantage in ("advantage", "disadvantage")
                    else assessment.get("advantage")
                )
                dc = body.dc if body.dc is not None else ruleset.difficulty_bands.get(assessment["difficulty"])

                if roll_outcome is None and not body.roll_check and not body.auto_roll:
                    chk = create_pending_check(
                        db,
                        PendingCheck(
                            campaign_id=cid,
                            world_id=wid,
                            turn_id=turn_id,
                            revision=rec.revision,
                            ruleset_id=ruleset.id,
                            core_roll=ruleset.core_roll,
                            label=f"{intent.title()} Check",
                            intent=intent,
                            message=body.message,
                            player_id=body.player_id,
                            modifier=body.modifier,
                            dc=dc,
                            difficulty=assessment["difficulty"],
                            advantage=adv,
                        ),
                    )
                    upsert_turn_record(
                        db,
                        TurnRecord(
                            turn_id=turn_id,
                            campaign_id=cid,
                            world_id=wid,
                            revision=rec.revision,
                            status="awaiting_roll",
                            player_id=body.player_id,
                            player_input=body.message,
                            intent=intent,
                            check_id=chk.check_id,
                        ),
                    )

                    async def _roll_prompt_sse():
                        yield f"data: {json.dumps({'type': 'roll_required', 'turn_id': turn_id, 'revision': rec.revision, 'check_id': chk.check_id, 'core_roll': ruleset.core_roll, 'intent': intent, 'label': chk.label, 'dc': dc, 'difficulty': assessment['difficulty'], 'advantage': adv, 'modifier': body.modifier, 'message': body.message})}\n\n"
                    return StreamingResponse(_roll_prompt_sse(), media_type="text/event-stream")

                if roll_outcome is None:
                    roll_outcome = roll_check(ruleset, modifier=body.modifier, dc=dc, advantage=adv)
                if (
                    ruleset.stakes != "plot_armor"
                    and roll_outcome.outcome in ("failure", "critical_failure")
                    and (intent in ("combat", "cast", "travel") or assessment["difficulty"] in ("hard", "deadly"))
                ):
                    is_crit_fail = roll_outcome.outcome == "critical_failure"
                    severity = await pipeline.assess_damage_severity(
                        player_input=body.message,
                        intent=intent,
                        critical_failure=is_crit_fail,
                    )
                    dmg_map = {"none": (0, 0), "minor": (1, 4), "serious": (1, 6), "lethal": (2, 6)}
                    n_dice, sides = dmg_map.get(severity, (1, 6))
                    if n_dice > 0 and is_crit_fail:
                        n_dice += 1
                    damage_taken = sum(random.randint(1, sides) for _ in range(n_dice)) if n_dice > 0 else 0
                    if damage_taken > 0:
                        new_hp = max(0, int(staged_vitals.get("hp", 20)) - damage_taken)
                        staged_vitals["hp"] = new_hp
                        staged_vitals["dead"] = new_hp <= 0
                        player_dead = staged_vitals["dead"]
                        dmg_note = (
                            f" — TOOK {damage_taken} DAMAGE ({severity}, HP {new_hp}/{staged_vitals['max_hp']})"
                            + (" — PLAYER DIED! Narrate defeat honestly." if player_dead else "")
                        )
                        roll_outcome = roll_outcome.model_copy(update={"summary": roll_outcome.summary + dmg_note})
                        staged_events.append((
                            "damage",
                            f"Took {damage_taken} damage ({severity})",
                            dmg_note,
                            {"hp": new_hp, "max_hp": staged_vitals["max_hp"], "severity": severity},
                        ))
                if pending_check is None:
                    staged_events.append(("dice_roll", f"{intent.title()} Check", roll_outcome.summary, roll_outcome.model_dump()))

            undo_before = _build_turn_undo_snapshot()
            query_vecs = await pipeline.embed.embed([body.message])
            semantic_snippets = (
                scope.search_semantic(
                    query_vecs[0],
                    top_k=8,
                    retired_world_ids=set(rec.retired_world_ids),
                    max_revision=rec.revision,
                )
                if query_vecs and query_vecs[0]
                else []
            )
            all_lore = _load_scoped_lore()
            pinned_lore = [e.to_snippet() for e in all_lore if e.pinned]
            candidate_lore = [e.to_snippet() for e in all_lore if not e.pinned]
            catalog_hints: list[str] = []
            if intent in ("combat", "use_item", "cast", "investigate"):
                cat_labels = _load_catalog_labels()
                if cat_labels:
                    low_msg = body.message.lower()
                    matched = [c for c in cat_labels if any(w in c.lower() for w in low_msg.split() if len(w) > 3)]
                    pool = matched[:40] if matched else cat_labels[:40]
                    catalog_hints = await pipeline.rerank_list(body.message, pool, top_n=3)

            kgk_snippets = scope.recall_recent(limit=8)
            combined_snippets: list[str] = []
            for s in candidate_lore + list(body.memory_snippets) + semantic_snippets + kgk_snippets + catalog_hints:
                if s and s not in combined_snippets and s not in pinned_lore:
                    combined_snippets.append(s)
            reranked = await pipeline.rerank_context(body.message, combined_snippets, top_n=6)
            recalled = pinned_lore + reranked
            recent_msgs = load_session_messages(db, cid, wid, limit=10, legacy_fallback=_is_legacy_default())
            history_text = "\n".join(f"{m['role']}: {m['content']}" for m in recent_msgs)
            snapshot = _snapshot(player_id=body.player_id)
            _, current_loc = _load_player()
            director_notes = _load_scoped_director()
            pruned_notes = director_notes
            if director_notes is not None and len(director_notes.chapter_summaries) > 4:
                kept_chapters = await pipeline.rerank_list(
                    body.message, director_notes.chapter_summaries, top_n=4
                )
                pruned_notes = director_notes.model_copy(update={"chapter_summaries": kept_chapters})

            local_ctx = scope.recall_local_world_context(current_loc, body.message)
            has_graph_world = any(
                local_ctx.get(k) for k in ("location_lines", "npc_lines", "faction_lines", "quest_lines")
            )
            if has_graph_world:
                if len(local_ctx.get("faction_lines") or []) > 3:
                    local_ctx["faction_lines"] = await pipeline.rerank_list(
                        body.message, local_ctx["faction_lines"], top_n=3
                    )
                if len(local_ctx.get("quest_lines") or []) > 3:
                    local_ctx["quest_lines"] = await pipeline.rerank_list(
                        body.message, local_ctx["quest_lines"], top_n=3
                    )
                director_text = format_scratchpad_for_prompt(pruned_notes, local_ctx)
            else:
                director_text = format_director_notes_for_prompt(pruned_notes)

            # DND-016: only TRIGGERED (not yet resolved) clocks emit consequence directives
            living_state = load_living_world(db, cid, wid)
            grounded_block = build_grounded_narration_context(living_state, current_location=current_loc)
            local_scene = _stoneglass_scene()
            if local_scene:
                grounded_block += "\nSTONEGLASS: These objects are physically present: " + ", ".join(f"{e['title']} ({e['kind']})" for e in local_scene["entities"])
                grounded_block += "\nOnly the committed nearby-object interactions can change this opening's clues, creature, merchant stock and quest status. Narrate roleplay freely without claiming an uncommitted clue, reward, combat victory or quest completion."
                if local_scene["quest"]:
                    grounded_block += f"\nOpening quest status: {local_scene['quest']['status']}"
                known = load_discovery(db, cid, wid).facts
                if known:
                    grounded_block += "\nPlayer's discovered facts: " + "; ".join(f.label for f in known[-10:])
            director_text = (grounded_block + "\n\n" + director_text).strip()

            triggered_clocks = [
                c for c in _load_scoped_clocks()
                if (c.status == "triggered") or (c.completed and c.status == "active")
            ]
            if triggered_clocks:
                cat_lines = "\n".join(
                    f"- {c.label}: {c.consequence or 'The threat strikes immediately and irreversibly!'}"
                    for c in triggered_clocks[:3]
                )
                director_text = (
                    "### CONSEQUENCE DUE — RESOLVE ONCE ON SCREEN\n"
                    "These clocks just filled and have NOT been resolved yet:\n"
                    + cat_lines
                    + "\n\n"
                    + director_text
                ).strip()
            if not rules_fit and not body.roll_check:
                director_text = (
                    "RULE FLEXIBILITY: Strict mechanical rules do NOT fit this beat — "
                    "prioritize natural story flow, genre logic, and player agency over forced DCs.\n\n"
                    + director_text
                ).strip()

            earned_interrupt = False
            is_quiet_turn = (not should_roll) and intent in ("roleplay", "ooc") and not story_shifted
            if triggered_clocks:
                is_quiet_turn = False
                earned_interrupt = True
            elif is_quiet_turn and director_notes is not None:
                earned_interrupt = await pipeline.check_earned_interrupt(
                    player_input=body.message,
                    planned_beats=director_notes.next_beats,
                    secret_twists=director_notes.secret_twists,
                )
                if earned_interrupt:
                    is_quiet_turn = False

            steer_parts: list[str] = []
            mode_hint = REPLY_MODE_HINTS.get(reply_mode)
            if mode_hint:
                steer_parts.append(f"MODE ({reply_mode}): {mode_hint}")
            if reply_mode == "conversation" or intent == "persuade":
                npc_vibe = await pipeline.pick_npc_voice(player_input=body.message, location=current_loc)
                if npc_vibe:
                    steer_parts.append(f"NPC VOICE: {npc_vibe}.")
            if steer_parts:
                director_text = ("\n".join(steer_parts) + "\n\n" + director_text).strip()

            if earned_interrupt and not triggered_clocks:
                director_text = (
                    "INTERRUPT NOW: The player just walked into a planned trap, ambush, or twist from your notebook! "
                    "Spring it immediately and naturally — break the quiet.\n\n"
                    + director_text
                ).strip()
            elif is_quiet_turn:
                director_text = (
                    "QUIET TURN: Nothing urgent is happening right now. Reply briefly (2–4 plain, natural sentences) "
                    "and do NOT invent an ambush, alarm, or emergency just to create action.\n\n"
                    + director_text
                ).strip()

            async def _sse():
                meta = {
                    "type": "meta",
                    "provisional": True,
                    "turn_id": turn_id,
                    "revision": rec.revision,
                    "intent": intent,
                    "scene_mood": scene_mood,
                    "roll": roll_outcome.model_dump() if roll_outcome else None,
                    "hp": staged_vitals.get("hp"),
                    "max_hp": staged_vitals.get("max_hp"),
                    "damage_taken": damage_taken,
                    "player_dead": player_dead,
                }
                yield f"data: {json.dumps(meta)}\n\n"
                collected: list[str] = []
                try:
                    async for tok in pipeline.stream_turn(
                        ruleset=ruleset,
                        state_snapshot=snapshot,
                        recalled_snippets=recalled,
                        history_text=history_text,
                        player_input=body.message,
                        intent=intent,
                        roll_outcome=roll_outcome,
                        director_notes=director_text,
                    ):
                        collected.append(tok)
                        yield f"data: {json.dumps({'type': 'token', 'provisional': True, 'turn_id': turn_id, 'text': tok})}\n\n"
                except Exception as exc:
                    # Leave NO partial authoritative mutation on generation failure
                    upsert_turn_record(
                        db,
                        TurnRecord(
                            turn_id=turn_id,
                            campaign_id=cid,
                            world_id=wid,
                            revision=rec.revision,
                            status="failed",
                            player_id=body.player_id,
                            player_input=body.message,
                            intent=intent,
                            committed=False,
                            error=str(exc),
                        ),
                    )
                    yield f"data: {json.dumps({'type': 'error', 'turn_id': turn_id, 'committed': False, 'message': str(exc)})}\n\n"
                    return

                full_reply = "".join(collected).strip()

                # Stage & commit authoritative state AFTER generation completes (DND-003)
                clocks = _load_scoped_clocks()
                ticked_ids = await pipeline.evaluate_clock_ticks(
                    clocks, player_input=body.message, dm_reply=full_reply
                )
                active_director = director_notes
                active_loc = current_loc
                known_locs = [loc.name for loc in (active_director.locations if active_director else [])]
                new_loc = await pipeline.detect_location_change(
                    player_input=body.message,
                    dm_reply=full_reply,
                    current_location=current_loc,
                    known_locations=known_locs,
                )
                if new_loc:
                    active_loc = new_loc

                if active_director is not None and active_director.factions:
                    combo_low = f"{body.message} {full_reply}".lower()
                    delta_map = {"warmer": 1, "unchanged": 0, "colder": -1, "hostile": -2}
                    for fac in active_director.factions:
                        if fac.name and fac.name.lower() in combo_low:
                            shift = await pipeline.assess_npc_reaction(
                                target_name=fac.name,
                                player_input=body.message,
                                dm_reply=full_reply,
                            )
                            delta = delta_map.get(shift, 0)
                            if delta:
                                fac.standing = max(-10, min(10, fac.standing + delta))
                                staged_events.append((
                                    "faction_standing",
                                    f"{fac.name}: {shift}",
                                    f"Standing shifted by {delta:+d} (now {fac.standing})",
                                    {"faction": fac.name, "standing": fac.standing},
                                ))

                prev_dm = next((m["content"] for m in reversed(recent_msgs) if m["role"] == "assistant"), "")
                stalling = await pipeline.check_is_stalling(
                    prev_dm_reply=prev_dm,
                    latest_dm_reply=full_reply,
                )

                director_updated = False
                if active_director is not None:
                    active_director.turn_counter += 1
                    if stalling or is_quiet_turn or story_shifted or should_replan_director(active_director, intent=intent):
                        try:
                            all_refl = scope.recall_episodes_for_reflection(
                                limit=0,
                                exclude_episode_ids=set(active_director.compacted_episode_ids),
                            )
                            active_director, _compacted = await compact_old_episodes(
                                llm_router,
                                notes=active_director,
                                episodes=all_refl.get("episodes") or [],
                            )
                            reflection = {
                                "visited_locations": all_refl.get("visited_locations") or [],
                                "episodes": (all_refl.get("episodes") or [])[-8:],
                            }
                            active_director, _ = await advance_director_plan(
                                llm_router,
                                notes=active_director,
                                clocks=clocks,
                                recent_history=history_text,
                                player_input=body.message,
                                dm_reply=full_reply,
                                ruleset=ruleset,
                                reflection=reflection,
                            )
                            director_updated = True
                        except Exception as exc:
                            print(f"[Director] Replan skipped ({exc})")

                # Apply all authoritative SQLite mutations together
                _push_scoped_undo(f"Turn: {body.message[:40]}", undo_before, commit=False)
                _save_scoped_character(staged_vitals, commit=False)
                if new_loc:
                    _sset("player_location", new_loc, commit=False)
                    disc = load_discovery(db, cid, wid)
                    record_discovery(disc, kind="location", key=current_loc, label=current_loc, source="turn", turn_id=turn_id)
                    record_discovery(disc, kind="location", key=new_loc, label=new_loc, source="turn", turn_id=turn_id)
                    record_discovery(disc, kind="route", key=route_key(current_loc, new_loc), label=f"{current_loc} ↔ {new_loc}", source="turn", turn_id=turn_id)
                    save_discovery(db, cid, wid, disc, commit=False)
                if ticked_ids:
                    for c in clocks:
                        if c.id in ticked_ids and not c.completed:
                            just_triggered = c.tick(1)
                            if just_triggered:
                                staged_events.append((
                                    "clock_triggered",
                                    f"Clock Filled: {c.label}",
                                    c.consequence or f"{c.label} reached {c.filled}/{c.segments}.",
                                    c.model_dump(),
                                ))
                    _save_scoped_clocks(clocks, commit=False)
                for ev_kind, ev_title, ev_detail, ev_payload in staged_events:
                    _record_scoped_event(ev_kind, ev_title, ev_detail, ev_payload, commit=False)
                if active_director is not None:
                    _save_scoped_director(active_director, commit=False)
                append_session_message(db, cid, wid, "user", body.message, commit=False, legacy_fallback=_is_legacy_default())
                append_session_message(db, cid, wid, "assistant", full_reply, commit=False, legacy_fallback=_is_legacy_default())
                new_revision = bump_revision(db, cid, wid, commit=True)

                # Derived, retryable KG & Vector projections (DND-006)
                proposal = await evaluate_turn_admission(
                    player_id=body.player_id,
                    player_input=body.message,
                    dm_reply=full_reply,
                    intent=intent,
                    location=active_loc,
                    scene_mood=scene_mood,
                    roll_summary=roll_outcome.summary if roll_outcome else "",
                    director_updated=director_updated or bool(ticked_ids),
                    decision_client=pipeline.decision,
                )
                admitted = bool(proposal.promote and proposal.episode is not None)
                indexed = False
                projection_errors: list[str] = []
                if admitted and proposal.episode is not None:
                    kg_ok = scope.record_episode(proposal.episode, revision=new_revision)
                    if not kg_ok:
                        err = scope.last_error or "KG episode write failed"
                        projection_errors.append(err)
                        enqueue_projection(db, cid, wid, {
                            "kind": "episode",
                            "turn_id": turn_id,
                            "revision": new_revision,
                            "error": err,
                            "episode_id": proposal.episode.episode_id,
                        })
                    texts = [rec_c.text for rec_c in proposal.episode.channels]
                    vecs = await pipeline.embed.embed(texts)
                    if vecs and len(vecs) == len(proposal.episode.channels):
                        all_vec_ok = True
                        for rec_c, vec in zip(proposal.episode.channels, vecs):
                            if vec:
                                ok = scope.upsert_vector(
                                    entity_id=rec_c.record_id,
                                    vector=vec,
                                    text=rec_c.text,
                                    model=pipeline.embed.model,
                                    metadata=rec_c.to_embedding_payload(),
                                    revision=new_revision,
                                )
                                if not ok:
                                    all_vec_ok = False
                                    projection_errors.append(scope.last_error or "Vector upsert failed")
                        indexed = kg_ok and all_vec_ok
                    elif not kg_ok:
                        indexed = False

                turn_rec = TurnRecord(
                    turn_id=turn_id,
                    campaign_id=cid,
                    world_id=wid,
                    revision=new_revision,
                    status="committed",
                    player_id=body.player_id,
                    player_input=body.message,
                    dm_reply=full_reply,
                    intent=intent,
                    location=active_loc,
                    hp=staged_vitals.get("hp"),
                    max_hp=staged_vitals.get("max_hp"),
                    damage_taken=damage_taken,
                    player_dead=player_dead,
                    clocks_ticked=ticked_ids,
                    check_id=pending_check.check_id if pending_check else None,
                    roll_summary=roll_outcome.summary if roll_outcome else "",
                    admitted=admitted,
                    committed=True,
                    indexed=indexed,
                    projection_errors=projection_errors,
                )
                upsert_turn_record(db, turn_rec, commit=True)

                gov_summary = await _run_governance_after_commit(
                    event_id=f"WEV-TURN-{turn_id}",
                    kind="player_action",
                    title=f"Turn: {body.message[:60]}",
                    detail=body.message[:200],
                    location=active_loc,
                    affected_entities=[body.player_id],
                    source="dm_turn",
                    discoverable=True,
                )
                latest_rev = gov_summary["revision"]
                chips = await pipeline.suggest_actions(full_reply, ruleset)
                yield f"data: {json.dumps({'type': 'done', 'turn_id': turn_id, 'revision': latest_rev, 'committed': True, 'text': full_reply, 'suggested_actions': chips, 'director_updated': director_updated, 'location': active_loc, 'clocks_ticked': ticked_ids, 'hp': staged_vitals.get('hp'), 'max_hp': staged_vitals.get('max_hp'), 'damage_taken': damage_taken, 'player_dead': player_dead, 'memory_promoted': admitted, 'admitted': admitted, 'indexed': indexed, 'projection_errors': projection_errors, 'memory_reason': proposal.reason, 'governance': gov_summary})}\n\n"

            return StreamingResponse(_sse(), media_type="text/event-stream")

    @router.post("/world/generate")
    async def world_generate(body: GenerateWorldBody, request: Request):
        _check_invite_token(request)
        cid, active_wid = _active_ids()
        if body.world_id:
            try:
                requested_wid = normalize_id(body.world_id, field_name="world_id")
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if requested_wid != active_wid and not body.adopt_world:
                raise HTTPException(
                    status_code=409,
                    detail=f"Requested world_id '{requested_wid}' does not match active world '{active_wid}'. Set adopt_world=true to switch.",
                )
        world = await generate_full_world(
            llm_router,
            concept=body.concept,
            style=body.style,
            world_id=body.world_id or active_wid,
        )
        gen_wid = slug_id(world.world_id)
        if gen_wid != active_wid:
            if not body.adopt_world:
                raise HTTPException(
                    status_code=409,
                    detail=f"Generated world_id '{gen_wid}' mismatches active world '{active_wid}'. Set adopt_world=true to adopt it.",
                )
            prev = _get_session_rec()
            set_active_session(db, cid, gen_wid, label=world.name, prev_session=prev)
            _switch_scope(cid, gen_wid)
        scope = _active_scope()
        if body.apply_ruleset:
            _save_ruleset(world.ruleset)
        _save_scoped_director(world.director_notes)
        if world.clocks:
            _save_scoped_clocks(world.clocks)
        if world.director_notes.starting_location:
            _sset("player_location", world.director_notes.starting_location)
        if world.lore_entries:
            _save_scoped_lore(world.lore_entries)
        edges = world.to_kg_edges()
        if edges:
            memory_hub.ingest_contract_edges(
                edges,
                export_namespaces=scope.visible_namespaces(),
            )
        return {
            "campaign_id": cid,
            "world_id": gen_wid,
            "name": world.name,
            "genre": world.genre,
            "tagline": world.tagline,
            "use_srd_catalog": world.use_srd_catalog,
            "starting_location": world.director_notes.starting_location,
            "ruleset": world.ruleset.model_dump(),
            "clocks": [c.model_dump() for c in world.clocks if not c.hidden],
            "lore_count": len(world.lore_entries),
            "custom_equipment": [x.model_dump() for x in world.custom_equipment],
            "custom_threats": [x.model_dump() for x in world.custom_threats],
        }

    # ── Save / Load / Reset (Versioned v2 — DND-005) ─────────────────────────

    _SAVES_KEY = "dm_save_slots"

    @router.get("/dm/saves")
    async def list_save_slots():
        slots = _sget(_SAVES_KEY, {}) or {}
        summaries = [
            {
                "slot_id": sid,
                "name": s.get("name", sid),
                "schema_version": s.get("schema_version", 1),
                "campaign_id": s.get("campaign_id", _active_ids()[0]),
                "world_id": s.get("world_id", _active_ids()[1]),
                "ts": s.get("ts", 0),
                "location": s.get("location", ""),
                "hp": s.get("hp"),
                "max_hp": s.get("max_hp"),
                "message_count": len(s.get("messages") or []),
            }
            for sid, s in slots.items()
        ]
        summaries.sort(key=lambda x: x["ts"], reverse=True)
        return {"saves": summaries}

    @router.post("/dm/saves")
    async def save_slot(body: SaveSlotBody, request: Request):
        _check_invite_token(request)
        slots = dict(_sget(_SAVES_KEY, {}) or {})
        sid = (body.slot_id or f"slot-{uuid.uuid4().hex[:8]}").strip()
        payload = _build_full_save_payload(name=body.name.strip() or sid)
        slots[sid] = payload
        _sset(_SAVES_KEY, slots)
        return {
            "slot_id": sid,
            "name": payload["name"],
            "schema_version": payload["schema_version"],
            "message_count": len(payload["messages"]),
        }

    @router.post("/dm/saves/{slot_id}/load")
    async def load_slot(slot_id: str, request: Request):
        _check_invite_token(request)
        slots = _sget(_SAVES_KEY, {}) or {}
        slot = slots.get(slot_id)
        if not slot:
            raise HTTPException(status_code=404, detail=f"Save slot '{slot_id}' not found.")
        _restore_save_payload(slot)
        return {
            "ok": True,
            "slot_id": slot_id,
            "name": slot.get("name", slot_id),
            "revision": _get_session_rec().revision,
        }

    @router.delete("/dm/saves/{slot_id}")
    async def delete_slot(slot_id: str, request: Request):
        _check_invite_token(request)
        slots = dict(_sget(_SAVES_KEY, {}) or {})
        if slot_id not in slots:
            raise HTTPException(status_code=404, detail=f"Save slot '{slot_id}' not found.")
        slots.pop(slot_id, None)
        _sset(_SAVES_KEY, slots)
        return {"ok": True, "deleted": slot_id}

    @router.post("/dm/reset")
    async def reset_campaign(body: ResetCampaignBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        reset_session_state(
            db,
            cid,
            wid,
            clear_lore=body.clear_lore,
            clear_character=body.clear_character,
            sync_legacy=_is_legacy_default(),
        )
        kg_removed = memory_hub.reset_campaign_and_world(world_id=wid)
        return {"ok": True, "campaign_id": cid, "world_id": wid, "kg_removed": kg_removed}

    @router.get("/dm/session")
    async def get_saved_session():
        """Return player-visible session state (no private Director notes or hidden clocks)."""
        cid, wid = _active_ids()
        rec = _get_session_rec()
        char = _load_scoped_character() or {}
        _, loc = _load_player()
        raw_msgs = load_session_messages(db, cid, wid, limit=60, legacy_fallback=_is_legacy_default())
        messages = [
            {
                "role": "dm" if m.get("role") in ("assistant", "dm") else "user",
                "content": m.get("content", ""),
            }
            for m in raw_msgs
        ]
        max_hp = int(char.get("max_hp") or 20)
        hp = int(char.get("hp")) if char.get("hp") is not None else max_hp
        return {
            "campaign_id": cid,
            "world_id": wid,
            "revision": rec.revision,
            "messages": messages,
            "location": loc if loc != "Starting Area" else "",
            "hp": hp,
            "max_hp": max_hp,
            "player_dead": bool(char.get("dead", False)),
            "character": char or None,
        }

    @router.get("/dm/director")
    async def get_director_notes(request: Request):
        _check_invite_token(request)
        notes = _load_scoped_director()
        return {"notes": notes.model_dump() if notes else None}

    @router.get("/kg/stats")
    async def kg_stats(request: Request):
        _check_diagnostics_access(request)
        return get_kg_stats(memory_hub.graph_path)

    @router.get("/kg/view", response_class=HTMLResponse)
    async def kg_view(request: Request, scope: str = "overview", limit: int = 300, q: str = ""):
        _check_diagnostics_access(request)
        return HTMLResponse(render_kg_pyvis_html(memory_hub.graph_path, scope=scope, limit=limit, query=q))

    @router.get("/memory/status")
    async def memory_status(request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        turns = load_turn_log(db, cid, wid)
        queue = load_projection_queue(db, cid, wid)
        return {
            "campaign_id": cid,
            "world_id": wid,
            "turns_committed": sum(1 for t in turns if t.committed),
            "turns_admitted": sum(1 for t in turns if t.admitted),
            "turns_indexed": sum(1 for t in turns if t.indexed),
            "pending_projections": len(queue),
            "recent_errors": [
                {"turn_id": t.turn_id, "errors": t.projection_errors}
                for t in turns[-10:]
                if t.projection_errors
            ],
        }

    @router.post("/memory/retry-projections")
    async def retry_projections(request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        queue = load_projection_queue(db, cid, wid)
        remaining: list[dict[str, Any]] = []
        retried = 0
        for item in queue:
            retried += 1
            # Placeholder replay keeps truthful status if store still fails
            if item.get("kind") == "episode":
                err = _active_scope().last_error
                if err:
                    item["last_retry_error"] = err
                    remaining.append(item)
            else:
                remaining.append(item)
        save_projection_queue(db, cid, wid, remaining)
        return {"retried": retried, "remaining": len(remaining)}

    @router.get("/diagnostics")
    async def get_diagnostics(request: Request):
        """Read-only diagnostic snapshot of services, KGK/NetworkX, Director, and LLM routing."""
        import sqlite3
        import httpx

        _check_diagnostics_access(request)
        rs = _get_ruleset()
        notes = load_director_notes(db)
        _, current_loc = _load_player()
        clocks = load_clocks(db)
        lore = load_lore_entries(db)

        async def _probe(url: str) -> dict[str, Any]:
            try:
                async with httpx.AsyncClient(timeout=1.2) as client:
                    resp = await client.get(url)
                    return {"url": url, "ok": resp.status_code < 500, "status": resp.status_code}
            except Exception as exc:
                return {"url": url, "ok": False, "error": type(exc).__name__}

        import asyncio

        qdrant_url = os.getenv("QDRANT_URL", "http://127.0.0.1:6335").rstrip("/")
        dec_url = os.getenv("DECIDE_URL", "http://127.0.0.1:8090").rstrip("/")
        emb_url = os.getenv("EMBED_URL", "http://127.0.0.1:8801/v1").rstrip("/")
        rrk_url = os.getenv("RERANK_URL", "http://127.0.0.1:8804/v1").rstrip("/")
        dec_s, emb_s, rrk_s, qdr_s = await asyncio.gather(
            _probe(f"{dec_url}/health"),
            _probe(f"{emb_url}/models"),
            _probe(f"{rrk_url}/models"),
            _probe(f"{qdrant_url}/collections"),
        )

        kg_info: dict[str, Any] = {
            "kgk_db_exists": memory_hub.kgk_db_path.exists(),
            "kgk_db_mb": round(memory_hub.kgk_db_path.stat().st_size / 1e6, 2) if memory_hub.kgk_db_path.exists() else 0.0,
            "graph_json_mb": round(memory_hub.graph_path.stat().st_size / 1e6, 2) if memory_hub.graph_path.exists() else 0.0,
            "journal_mode": "unknown",
            "entities": 0,
            "statements": 0,
            "collection": memory_hub.collection_name,
        }
        if memory_hub.kgk_db_path.exists():
            try:
                conn = sqlite3.connect(f"file:{memory_hub.kgk_db_path}?mode=ro", uri=True)
                kg_info["journal_mode"] = str(conn.execute("PRAGMA journal_mode").fetchone()[0])
                kg_info["entities"] = int(conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0])
                kg_info["statements"] = int(conn.execute("SELECT COUNT(*) FROM statements").fetchone()[0])
                conn.close()
            except Exception as exc:
                kg_info["error"] = str(exc)

        return {
            "ok": True,
            "version": "2.0.0",
            "port": int(os.getenv("DND_APP_PORT", "8001")),
            "campaign_id": memory_hub.campaign_id,
            "world_id": campaign_scope.world_id,
            "llm": {
                **llm_router.status(),
                "dm_voice_model_override": rs.voice.dm_voice_model,
            },
            "speech": {
                "enabled": speech.enabled,
                "configured": speech.configured,
                "tts_model": speech.tts_model,
            },
            "services": {
                "decision": dec_s,
                "embeddings": emb_s,
                "reranker": rrk_s,
                "qdrant": qdr_s,
            },
            "kg": kg_info,
            "director": {
                "initialized": notes is not None,
                "turn_counter": notes.turn_counter if notes else 0,
                "last_planned_turn": notes.last_planned_turn if notes else 0,
                "chapters": len(notes.chapter_summaries) if notes else 0,
                "compacted_episodes": len(notes.compacted_episode_ids) if notes else 0,
                "starting_location": notes.starting_location if notes else "",
                "current_location": current_loc,
            },
            "counts": {
                "clocks": len(clocks),
                "lore_entries": len(lore),
                "active_ruleset": rs.id,
            },
        }

    @router.post("/dm/start")
    async def dm_start_story(body: StartStoryBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        scope = _active_scope()
        ruleset = _get_ruleset()
        notes = _load_scoped_director()
        is_existing_resume = (notes is not None) and (not body.world_idea.strip()) and (not body.new_run)

        char = _load_scoped_character() or {"name": "Adventurer", "level": 1, "ac": 12}
        char["max_hp"] = int(char.get("max_hp") or 20)
        # DND-002: do NOT heal a dead character when resuming an existing story
        if not is_existing_resume and (body.new_run or char.get("hp") is None):
            char["hp"] = char["max_hp"]
            char["dead"] = False
            _save_scoped_character(char)
        elif char.get("hp") is None:
            char["hp"] = char["max_hp"]
            char["dead"] = False
            _save_scoped_character(char)

        char_summary = (
            f"{char.get('name', 'Adventurer')} Lv {char.get('level', 1)} "
            f"{char.get('race', '')} {char.get('character_class') or char.get('class', '')}"
        ).strip()
        if char.get("goal"):
            char_summary += f" | Goal: {char['goal']}"
        if char.get("flaw"):
            char_summary += f" | Flaw: {char['flaw']}"
        if char.get("backstory"):
            char_summary += f" | Backstory: {str(char['backstory'])[:220]}"

        if notes is None or body.world_idea.strip() or body.new_run:
            try:
                notes, starter_clocks = await generate_world_blueprint(
                    llm_router,
                    ruleset=ruleset,
                    world_idea=body.world_idea,
                    character_summary=char_summary,
                )
                _save_scoped_director(notes)
                # DND-002: avoid duplicating starter clocks with the same label
                if starter_clocks:
                    existing_clocks = _load_scoped_clocks()
                    existing_labels = {c.label.strip().lower() for c in existing_clocks}
                    unique_new = [c for c in starter_clocks if c.label.strip().lower() not in existing_labels]
                    if unique_new:
                        _save_scoped_clocks(existing_clocks + unique_new)
                if notes.starting_location:
                    _sset("player_location", notes.starting_location)
                edges = director_notes_to_edges(notes, world_id=scope.world_id)
                if edges:
                    memory_hub.ingest_contract_edges(
                        edges,
                        export_namespaces=scope.visible_namespaces(),
                    )
            except Exception as exc:
                print(f"[Director] Genesis pass skipped ({exc})")

        snapshot = _snapshot(player_id=body.player_id)
        director_block = format_director_notes_for_prompt(notes)
        opening_prompt = (
            "Introduce the campaign like a good human DM sitting down at the table. "
            "Start with plain, clear context — NO alarm bells or sudden ambush yet:\n"
            "- Where the player is and what the place actually feels like right now.\n"
            "- Why they're here (using their background/goal/premise if given).\n"
            "- One or two grounded details or people nearby they could check out.\n"
            "Keep it short (50–75 words, in 1–2 brief paragraphs), talk like a normal person, and leave it open — "
            "do NOT give a multiple-choice list.\n\n"
            f"World / Hook: {body.world_idea or ruleset.genre}\n\n"
            f"{director_block}\n\n"
            f"{snapshot}"
        )
        text = await llm_router.generate_text(
            opening_prompt,
            task_type="story",
            system_prompt=pipeline.build_system_prompt(ruleset),
            model_override=ruleset.voice.dm_voice_model.strip() or None,
        )
        append_session_message(db, cid, wid, "assistant", text, legacy_fallback=_is_legacy_default())
        scope.record_turn(
            player_id=body.player_id,
            player_input="[STORY_START]",
            dm_reply=text,
            intent="story_start",
            location=(notes.starting_location if notes else ""),
        )
        chips = await pipeline.suggest_actions(text, ruleset)
        return {
            "campaign_id": cid,
            "world_id": wid,
            "resumed": is_existing_resume,
            "text": text,
            "suggested_actions": chips,
            "starting_location": notes.starting_location if notes else "",
            "hp": char["hp"],
            "max_hp": char["max_hp"],
            "player_dead": bool(char.get("dead", False)),
        }

    @router.post("/dm/recap")
    async def dm_recap(request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        ruleset = _get_ruleset()
        recent = load_session_messages(db, cid, wid, limit=16, legacy_fallback=_is_legacy_default())
        if not recent:
            return {"recap": "Your story hasn't begun yet. Start Session Zero or tell the DM where you begin."}
        history_text = "\n".join(f"{m['role']}: {m['content']}" for m in recent)
        char = _load_scoped_character() or {}
        recap = await pipeline.generate_recap(history_text, ruleset, char.get("name", ""))
        return {"recap": recap}

    @router.post("/dm/session-zero")
    async def session_zero_pitch(body: SessionZeroBody, request: Request):
        _check_invite_token(request)
        ruleset = _get_ruleset()
        pitch = await pipeline.pitch_session_zero(
            world_idea=body.world_idea,
            style=body.style,
            ruleset=ruleset,
        )
        return pitch

    @router.post("/dm/undo")
    async def undo_last(request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        entry = _pop_scoped_undo()
        if not entry:
            raise HTTPException(status_code=404, detail="Nothing to undo.")
        state = entry.get("state") or {}
        if _RULESET_KEY in state:
            _save_ruleset(RuleSet.model_validate(state[_RULESET_KEY]))
        if "active_character" in state:
            _sset("active_character", state["active_character"], commit=False)
            if _is_legacy_default() and isinstance(state["active_character"], dict):
                save_character(db, state["active_character"])
        if "player_location" in state:
            _sset("player_location", state["player_location"], commit=False)
        if "player_gold" in state:
            _sset("player_gold", state["player_gold"], commit=False)
        if "clocks" in state:
            _sset("dynamic_clocks", state["clocks"], commit=False)
        if "dynamic_clocks" in state:
            _sset("dynamic_clocks", state["dynamic_clocks"], commit=False)
        if "mechanic_events" in state:
            _sset("mechanic_events", state["mechanic_events"], commit=False)
        if "dm_director_notes" in state:
            _sset("dm_director_notes", state["dm_director_notes"], commit=False)
        if "messages" in state:
            replace_session_messages(
                db,
                cid,
                wid,
                list(state["messages"] or []),
                sync_legacy=_is_legacy_default(),
                commit=False,
            )
        new_rev = bump_revision(db, cid, wid, commit=True)
        return {"undone": entry["label"], "ts": entry["ts"], "revision": new_rev}

    # ── Speech (ElevenLabs server-side) ──────────────────────────────────────

    @router.get("/speech/status")
    async def speech_status():
        return {
            "enabled": speech.enabled,
            "configured": speech.configured,
            "tts_model": speech.tts_model,
            "stt_model": speech.stt_model,
            "default_voice_id": speech.default_voice_id,
        }

    @router.post("/speech/tts")
    async def speech_tts(body: TtsRequest, request: Request):
        _check_invite_token(request)
        rs = _get_ruleset()
        voice_id = body.voice_id or rs.voice.dm_voice_id or None
        model_id = body.model_id or rs.voice.dm_tts_model or None
        try:
            audio = await speech.synthesize(
                body.text,
                voice_id=voice_id,
                model_id=model_id,
                emotion=body.emotion,
                cues=body.cues,
                base_settings=rs.voice.dm_voice_settings,
            )
            return Response(content=audio, media_type="audio/mpeg")
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/speech/stt")
    async def speech_stt(request: Request, file: UploadFile = File(...)):
        _check_invite_token(request)
        data = await file.read()
        try:
            text = await speech.transcribe(
                data,
                filename=file.filename or "audio.webm",
                content_type=file.content_type or "audio/webm",
            )
            return {"text": text}
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/speech/voices")
    async def speech_voices():
        try:
            return {"voices": await speech.list_voices()}
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    # ── World Lorebook (SQLite + KGK world:* + Qdrant dnd_kgk_768) ───────────

    @router.get("/lore")
    async def list_lore():
        return {"entries": [e.model_dump() for e in _load_scoped_lore()]}

    @router.post("/lore")
    async def add_lore(entry: LoreEntry, request: Request):
        _check_invite_token(request)
        scope = _active_scope()
        entries = _load_scoped_lore()
        entries.append(entry)
        _save_scoped_lore(entries)
        scope.record_lore(
            entry_id=entry.id,
            title=entry.title,
            content=entry.content,
            category=entry.category,
            keywords=entry.keywords,
        )
        vecs = await pipeline.embed.embed([entry.to_snippet()])
        if vecs and vecs[0]:
            scope.upsert_vector(
                entity_id=f"lore:{entry.id}",
                vector=vecs[0],
                text=entry.to_snippet(),
                model=pipeline.embed.model,
                metadata={"category": entry.category, "title": entry.title, "entry_id": entry.id},
                revision=_get_session_rec().revision,
            )
        return entry.model_dump()

    @router.post("/lore/import")
    async def import_lore(body: dict[str, Any], request: Request):
        _check_invite_token(request)
        scope = _active_scope()
        raw = body.get("markdown") if "markdown" in body else body
        parsed = parse_lorebook_import(raw)
        if not parsed:
            raise HTTPException(status_code=400, detail="No valid lore entries found to import.")
        existing = _load_scoped_lore()
        existing.extend(parsed)
        _save_scoped_lore(existing)
        for entry in parsed:
            scope.record_lore(
                entry_id=entry.id,
                title=entry.title,
                content=entry.content,
                category=entry.category,
                keywords=entry.keywords,
            )
        vecs = await pipeline.embed.embed([e.to_snippet() for e in parsed])
        if vecs:
            rev = _get_session_rec().revision
            for entry, vec in zip(parsed, vecs):
                if vec:
                    scope.upsert_vector(
                        entity_id=f"lore:{entry.id}",
                        vector=vec,
                        text=entry.to_snippet(),
                        model=pipeline.embed.model,
                        metadata={"category": entry.category, "title": entry.title, "entry_id": entry.id},
                        revision=rev,
                    )
        return {"imported": len(parsed), "entries": [e.model_dump() for e in parsed]}

    @router.delete("/lore/{entry_id}")
    async def delete_lore(entry_id: str, request: Request):
        _check_invite_token(request)
        entries = [e for e in _load_scoped_lore() if e.id != entry_id]
        _save_scoped_lore(entries)
        return {"ok": True}

    # ── Campaign Export / Import (Versioned v2 — DND-005) ────────────────────

    @router.get("/campaign/export")
    async def export_campaign(request: Request):
        _check_invite_token(request)
        return _build_full_save_payload(name="Export")

    @router.post("/campaign/import")
    async def import_campaign(bundle: dict[str, Any], request: Request):
        _check_invite_token(request)
        _restore_save_payload(bundle)
        return {"ok": True, "revision": _get_session_rec().revision}

    # ── P1: Player-Visible State & Discovery Projection (DND-008) ────────────

    def _player_view_payload() -> dict[str, Any]:
        cid, wid = _active_ids()
        rec = _get_session_rec()
        gold, loc = _load_player()
        disc = load_discovery(db, cid, wid)
        journal = load_player_journal(db, cid, wid)
        view = build_player_state_view(
            campaign_id=cid,
            world_id=wid,
            revision=rec.revision,
            current_location=loc,
            character=_load_scoped_character(),
            inventory=inventory_engine.get_inventory(),
            gold=gold,
            clocks=_load_scoped_clocks(),
            director_notes=_load_scoped_director(),
            discovery=disc,
            journal_entries=journal,
            mechanic_events=_load_scoped_mechanic_events(),
        )
        if (_sget("starter_run", {}) or {}).get("starter_id") == "open_road":
            from core.player_view import PlayerQuestView
            living = load_living_world(db, cid, wid)
            for quest in living.quest_records:
                if quest.title == "The Missing Ships" and quest.is_player_visible:
                    view.visible_quests = [q for q in view.visible_quests if q.title != quest.title]
                    view.visible_quests.append(PlayerQuestView(title=quest.title, kind="story", summary=quest.summary, status=quest.status))
        return view.model_dump()

    @router.get("/state/player")
    async def get_player_state():
        """Typed, revisioned player-facing state with strict privacy filtering."""
        return _player_view_payload()

    @router.post("/state/discover")
    async def discover_world_fact(body: DiscoverBody, request: Request):
        """Explicitly reveal a location, route, NPC, faction, quest, or fact to the player."""
        _check_invite_token(request)
        valid_kinds = {"location", "route", "npc", "faction", "quest", "fact"}
        if body.kind not in valid_kinds:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid discovery kind '{body.kind}'. Must be one of {sorted(valid_kinds)}.",
            )
        cid, wid = _active_ids()
        disc = load_discovery(db, cid, wid)
        added = record_discovery(
            disc,
            kind=body.kind,  # type: ignore[arg-type]
            key=body.key,
            label=body.label,
            source=body.source,
            event_id=body.event_id,
            turn_id=body.turn_id,
        )
        save_discovery(db, cid, wid, disc, commit=False)
        if added:
            _record_scoped_event(
                "discovery",
                f"Discovered {body.kind}: {body.label or body.key}",
                body.journal_note or f"New {body.kind} recorded.",
                {"kind": body.kind, "key": body.key},
                commit=False,
            )
            if body.journal_note or body.kind in ("location", "quest", "fact"):
                append_journal_entry(
                    db,
                    cid,
                    wid,
                    PlayerJournalEntry(
                        event_id=body.event_id or f"disc:{body.kind}:{body.key.lower()}",
                        category="discovery" if body.kind != "quest" else "quest",
                        title=f"Discovered: {body.label or body.key}",
                        detail=body.journal_note or f"Revealed via {body.source}.",
                    ),
                    commit=False,
                )
        new_rev = bump_revision(db, cid, wid, commit=True) if added else _get_session_rec().revision
        return {"added": added, "revision": new_rev, "state": _player_view_payload()}

    # ── P1: Discovered-World Map & Travel Validation (DND-010) ───────────────

    @router.get("/map")
    async def get_world_map():
        cid, wid = _active_ids()
        rec = _get_session_rec()
        _, loc = _load_player()
        disc = load_discovery(db, cid, wid)
        notes = _load_scoped_director()
        view = build_player_state_view(
            campaign_id=cid,
            world_id=wid,
            revision=rec.revision,
            current_location=loc,
            character=_load_scoped_character(),
            inventory=inventory_engine.get_inventory(),
            gold=0,
            clocks=[],
            director_notes=notes,
            discovery=disc,
            journal_entries=[],
            mechanic_events=[],
        )
        reachable = get_reachable_destinations(loc, disc, notes)
        return {
            "campaign_id": cid,
            "world_id": wid,
            "revision": rec.revision,
            "current_location": loc,
            "locations": [lv.model_dump() for lv in view.discovered_locations],
            "routes": view.known_routes,
            "reachable_destinations": reachable,
        }

    @router.post("/travel")
    async def travel_to_location(body: TravelBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        rec = _get_session_rec()
        if body.expected_revision is not None and body.expected_revision != rec.revision:
            raise HTTPException(
                status_code=409,
                detail=f"Stale revision {body.expected_revision}; current revision is {rec.revision}.",
            )
        dest = (body.destination or "").strip()
        if not dest:
            raise HTTPException(status_code=400, detail="Destination is required.")
        _, current_loc = _load_player()
        is_stoneglass = (_sget("starter_run", {}) or {}).get("starter_id") == "open_road"
        if is_stoneglass and (_load_scoped_character() or {}).get("dead"):
            raise HTTPException(status_code=400, detail="Your hero cannot travel.")
        disc = load_discovery(db, cid, wid)
        notes = _load_scoped_director()
        reachable = get_reachable_destinations(current_loc, disc, notes)
        match = next((r for r in reachable if r.lower() == dest.lower()), None)
        if match is None:
            raise HTTPException(
                status_code=400,
                detail=f"'{dest}' is not reachable from '{current_loc}' via known routes.",
            )
        _sset("player_location", match, commit=False)
        record_discovery(disc, kind="location", key=match, label=match, source="travel")
        record_discovery(disc, kind="route", key=route_key(current_loc, match), label=f"{current_loc} ↔ {match}", source="travel")
        save_discovery(db, cid, wid, disc, commit=False)
        _record_scoped_event("travel", f"Traveled to {match}", f"Departed {current_loc} and arrived at {match}.", {"from": current_loc, "to": match}, commit=False)
        # DND-013: travel advances deterministic world time by 30 minutes
        living_state = load_living_world(db, cid, wid)
        scoped_clocks = _load_scoped_clocks()
        tick_summary = advance_world_time(
            living_state,
            minutes=30,
            action_id=f"travel:{rec.revision}:{current_loc}->{match}",
            clocks=scoped_clocks,
        )
        save_living_world(db, cid, wid, living_state, commit=False)
        _save_scoped_clocks(scoped_clocks, commit=False)
        append_journal_entry(
            db,
            cid,
            wid,
            PlayerJournalEntry(
                category="travel",
                title=f"Arrived at {match}",
                detail=f"Traveled from {current_loc} via a known route (+30 min).",
            ),
            commit=False,
        )
        if is_stoneglass:
            from core.stoneglass import StoneglassProgress, scene_entities
            bp = _sget("world_blueprint", {}) or {}
            local_entities = scene_entities(match, StoneglassProgress.model_validate(_sget("stoneglass_progress", {}) or {}),
                living_state, bp, load_merchants(db, cid, wid))
            for entity in local_entities:
                if entity["kind"] == "npc":
                    record_discovery(disc, kind="npc", key=entity["title"], label=entity["title"], source="arrival")
                elif entity["kind"] == "creature":
                    record_discovery(disc, kind="fact", key=f"creature:{entity['id']}", label=entity["title"], source="arrival")
            save_discovery(db, cid, wid, disc, commit=False)
            description = next((l.get("description", "") for l in (_sget("world_blueprint", {}) or {}).get("locations", []) if l["name"] == match), "")
            append_session_message(db, cid, wid, "user", f"Travel to {match}.", commit=False)
            append_session_message(db, cid, wid, "assistant", f"You arrive at {match}. {description}", commit=False)
        new_rev = bump_revision(db, cid, wid, commit=True)
        gov_summary = await _run_governance_after_commit(
            event_id=f"WEV-TRV-{new_rev}-{match[:16].replace(' ', '_')}",
            kind="player_action",
            title=f"Traveled to {match}",
            detail=f"Departed {current_loc} and arrived at {match}.",
            location=match,
            affected_entities=["player_1"],
            source="travel",
            discoverable=True,
        )
        return {
            "ok": True,
            "from": current_loc,
            "location": match,
            "revision": gov_summary["revision"],
            "world_time": living_state.world_time,
            "tick_summary": tick_summary,
            "reachable_destinations": get_reachable_destinations(match, disc, notes),
            "governance": gov_summary,
        }

    # ── P1: Character Sheet & Inventory Actions (DND-011) ────────────────────

    def _sync_inventory_state() -> dict[str, Any]:
        _sset("inventory_items", [i.model_dump() for i in inventory_engine.items], commit=False)
        if _is_legacy_default():
            _upsert(db, "inventory_items", [i.model_dump() for i in inventory_engine.items])
        cid, wid = _active_ids()
        new_rev = bump_revision(db, cid, wid, commit=True)
        from core.mechanics.inventory import EquipmentSlot
        return {
            **inventory_engine.get_inventory(),
            "available_slots": EquipmentSlot.ALL_SLOTS,
            "revision": new_rev,
        }

    @router.get("/inventory")
    async def get_inventory():
        from core.mechanics.inventory import EquipmentSlot
        return {
            **inventory_engine.get_inventory(),
            "available_slots": EquipmentSlot.ALL_SLOTS,
            "revision": _get_session_rec().revision,
        }

    @router.post("/inventory/items")
    async def add_inventory_item(body: AddItemBody, request: Request):
        _check_invite_token(request)
        from core.mechanics.inventory import InventoryItem
        item_id = (body.id or f"ITM-{uuid.uuid4().hex[:8].upper()}").strip()
        if any(i.id == item_id for i in inventory_engine.items):
            raise HTTPException(status_code=409, detail=f"Item id '{item_id}' already exists.")
        item = InventoryItem(
            id=item_id,
            name=body.name.strip(),
            item_category=body.item_category,
            weight=max(0.0, float(body.weight)),
            rarity=body.rarity,
            slot=body.slot,
            stat_modifiers=dict(body.stat_modifiers or {}),
            damage_dice=body.damage_dice,
        )
        res = inventory_engine.add_item(item)
        if not res.get("success"):
            raise HTTPException(status_code=400, detail=res.get("reason", "Could not add item."))
        return {"result": res, "inventory": _sync_inventory_state()}

    @router.delete("/inventory/items/{item_id}")
    async def remove_inventory_item(item_id: str, request: Request):
        _check_invite_token(request)
        res = inventory_engine.remove_item(item_id)
        if not res.get("success"):
            raise HTTPException(status_code=404, detail=res.get("reason", "Item not found."))
        return {"result": res, "inventory": _sync_inventory_state()}

    @router.post("/inventory/equip")
    async def equip_inventory_item(body: EquipBody, request: Request):
        _check_invite_token(request)
        res = inventory_engine.equip_item(body.item_id, body.slot)
        if not res.get("success"):
            status_code = 404 if "not in inventory" in str(res.get("reason", "")).lower() else 400
            raise HTTPException(status_code=status_code, detail=res.get("reason", "Cannot equip item."))
        return {"result": res, "inventory": _sync_inventory_state()}

    @router.post("/inventory/unequip")
    async def unequip_inventory_item(body: UnequipBody, request: Request):
        _check_invite_token(request)
        res = inventory_engine.unequip_item(body.item_id)
        if not res.get("success"):
            raise HTTPException(status_code=400, detail=res.get("reason", "Item is not equipped."))
        return {"result": res, "inventory": _sync_inventory_state()}

    # ── P1: Quest Journal & Relationship Feedback (DND-012) ──────────────────

    @router.get("/journal")
    async def get_journal_view():
        view = _player_view_payload()
        return {
            "campaign_id": view["campaign_id"],
            "world_id": view["world_id"],
            "revision": view["revision"],
            "entries": view["journal_entries"],
            "quests": view["visible_quests"],
            "factions": view["visible_factions"],
            "npcs": view["visible_npcs"],
            "facts": view["discovered_facts"],
            "consequences": view["recent_consequences"],
        }

    @router.post("/journal")
    async def add_journal_entry(body: JournalEntryBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        valid_cats = {"quest", "discovery", "travel", "relationship", "consequence", "note"}
        if body.category not in valid_cats:
            raise HTTPException(status_code=400, detail=f"Invalid journal category '{body.category}'.")
        entry = PlayerJournalEntry(
            entry_id=body.entry_id or f"JRN-{uuid.uuid4().hex[:8].upper()}",
            event_id=body.event_id,
            category=body.category,  # type: ignore[arg-type]
            title=body.title.strip(),
            detail=body.detail.strip(),
        )
        added = append_journal_entry(db, cid, wid, entry)
        return {"added": added, "entry": entry.model_dump(), "revision": _get_session_rec().revision}

    # ── P2: Living World Simulation Routes (DND-013 – DND-018) ───────────────

    @router.get("/world/time")
    async def get_world_time():
        cid, wid = _active_ids()
        lw = load_living_world(db, cid, wid)
        return {
            "campaign_id": cid,
            "world_id": wid,
            "world_time": lw.world_time,
            "rng_seed": lw.rng_seed,
            "pending_events": len(lw.pending_events),
            "resolved_events": [e.model_dump() for e in lw.resolved_events[-15:] if e.discoverable],
            "last_tick_summary": lw.last_tick_summary,
        }

    @router.post("/world/wait")
    async def wait_world_time(body: WaitTimeBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        lw = load_living_world(db, cid, wid)
        clocks = _load_scoped_clocks()
        action_id = (body.action_id or f"wait:{uuid.uuid4().hex[:8]}").strip()
        summary = advance_world_time(
            lw,
            minutes=max(0, body.minutes),
            action_id=action_id,
            clocks=clocks,
            max_actors_per_tick=max(1, body.max_actors_per_tick),
            max_events_per_tick=max(1, body.max_events_per_tick),
        )
        save_living_world(db, cid, wid, lw, commit=False)
        _save_scoped_clocks(clocks, commit=False)
        rev = bump_revision(db, cid, wid, commit=True) if not summary.get("skipped_duplicate") else _get_session_rec().revision
        gov_summary: dict[str, Any] = {"skipped": "duplicate_action_id"}
        if not summary.get("skipped_duplicate"):
            gov_summary = await _run_governance_after_commit(
                event_id=f"WEV-WAIT-{action_id[:24]}",
                kind="clock_consequence",
                title=f"World advanced +{max(0, body.minutes)}m",
                detail=f"Time elapsed to {lw.world_time}.",
                source="world_wait",
                discoverable=False,
            )
            rev = _get_session_rec().revision
        return {"ok": True, "revision": rev, "summary": summary, "world_time": lw.world_time, "governance": gov_summary}

    @router.get("/world/actors")
    async def get_world_actors(request: Request, include_private: bool = False):
        if include_private:
            _check_invite_token(request)
        cid, wid = _active_ids()
        lw = load_living_world(db, cid, wid)
        if include_private:
            return {"actors": [a.model_dump() for a in lw.npc_actors]}
        disc = load_discovery(db, cid, wid)
        known_names = {n.lower() for n in disc.npcs}
        safe_actors = [
            {
                "npc_id": a.npc_id,
                "name": a.name,
                "role": a.role,
                "location": a.location,
                "faction": a.faction,
                "status": a.status,
            }
            for a in lw.npc_actors
            if a.name.lower() in known_names or a.npc_id.lower() in known_names
        ]
        return {"actors": safe_actors}

    @router.get("/world/factions")
    async def get_world_factions(request: Request, include_private: bool = False):
        if include_private:
            _check_invite_token(request)
        cid, wid = _active_ids()
        lw = load_living_world(db, cid, wid)
        if include_private:
            return {"factions": [f.model_dump() for f in lw.faction_states]}
        disc = load_discovery(db, cid, wid)
        known = {n.lower() for n in disc.factions}
        safe_factions = [
            {
                "faction_id": f.faction_id,
                "name": f.name,
                "standing": f.standing,
                "active_operations": sum(1 for o in f.operations if o.status == "active"),
            }
            for f in lw.faction_states
            if f.name.lower() in known or f.faction_id.lower() in known
        ]
        return {"factions": safe_factions}

    @router.post("/world/factions/{faction_id}/intervene")
    async def intervene_faction(faction_id: str, body: FactionInterveneBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        lw = load_living_world(db, cid, wid)
        fac = apply_faction_intervention(
            lw,
            faction_id,
            standing_delta=body.standing_delta,
            resource_delta=body.resource_delta,
            disrupt_operation=body.disrupt_operation,
        )
        if fac is None:
            raise HTTPException(status_code=404, detail=f"Faction '{faction_id}' not found.")
        save_living_world(db, cid, wid, lw, commit=False)
        rev = bump_revision(db, cid, wid, commit=True)
        return {"ok": True, "revision": rev, "faction": fac.model_dump()}

    @router.get("/world/quests")
    async def get_world_quests(request: Request, include_private: bool = False):
        if include_private:
            _check_invite_token(request)
        cid, wid = _active_ids()
        lw = load_living_world(db, cid, wid)
        if include_private:
            return {"quests": [q.model_dump() for q in lw.quest_records]}
        return {"quests": [q.model_dump() for q in lw.quest_records if q.is_player_visible]}

    # ── P3: Trade, Rest, Encounters & Showcase (DND-019 – DND-021) ───────────

    @router.get("/trade/merchants")
    async def list_merchants():
        cid, wid = _active_ids()
        merchants = load_merchants(db, cid, wid)
        return {"merchants": [m.model_dump() for m in merchants.values()], "player_gold": int(_sget("player_gold", 0) or 0)}

    @router.post("/trade/buy")
    async def trade_buy(body: TradeBuyBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        merchants = load_merchants(db, cid, wid)
        gold, _ = _load_player()
        lw = load_living_world(db, cid, wid)
        ok, new_gold, msg = execute_purchase(
            merchants=merchants,
            inventory=inventory_engine,
            player_gold=gold,
            merchant_id=body.merchant_id,
            item_id=body.item_id,
            processed_ids=lw.processed_action_ids,
            action_id=body.action_id or "",
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        save_merchants(db, cid, wid, merchants, commit=False)
        _sset("player_gold", new_gold, commit=False)
        _sset("inventory_items", [i.model_dump() for i in inventory_engine.items], commit=False)
        save_living_world(db, cid, wid, lw, commit=False)
        rev = bump_revision(db, cid, wid, commit=True)
        return {"ok": True, "message": msg, "player_gold": new_gold, "revision": rev, "inventory": inventory_engine.get_inventory()}

    @router.post("/trade/sell")
    async def trade_sell(body: TradeSellBody, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        merchants = load_merchants(db, cid, wid)
        gold, _ = _load_player()
        ok, new_gold, msg = execute_sale(
            merchants=merchants,
            inventory=inventory_engine,
            player_gold=gold,
            merchant_id=body.merchant_id,
            item_id=body.item_id,
            price=body.price,
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        save_merchants(db, cid, wid, merchants, commit=False)
        _sset("player_gold", new_gold, commit=False)
        _sset("inventory_items", [i.model_dump() for i in inventory_engine.items], commit=False)
        rev = bump_revision(db, cid, wid, commit=True)
        return {"ok": True, "message": msg, "player_gold": new_gold, "revision": rev, "inventory": inventory_engine.get_inventory()}

    @router.post("/rest")
    async def rest_party(body: RestBody, request: Request):
        _check_invite_token(request)
        if body.kind not in ("short", "long"):
            raise HTTPException(status_code=400, detail="Rest kind must be 'short' or 'long'.")
        cid, wid = _active_ids()
        lw = load_living_world(db, cid, wid)
        clocks = _load_scoped_clocks()
        action_id = (body.action_id or f"rest:{uuid.uuid4().hex[:8]}").strip()
        minutes = 60 if body.kind == "short" else 480
        summary = advance_world_time(lw, minutes=minutes, action_id=action_id, clocks=clocks)
        char = _load_scoped_character() or {"name": "Adventurer", "hp": 20, "max_hp": 20}
        if not summary.get("skipped_duplicate") and not char.get("dead"):
            max_hp = int(char.get("max_hp") or 20)
            cur_hp = int(char["hp"]) if char.get("hp") is not None else max_hp
            char["hp"] = max_hp if body.kind == "long" else min(max_hp, cur_hp + 5)
            _save_scoped_character(char, commit=False)
        save_living_world(db, cid, wid, lw, commit=False)
        _save_scoped_clocks(clocks, commit=False)
        rev = bump_revision(db, cid, wid, commit=True) if not summary.get("skipped_duplicate") else _get_session_rec().revision
        return {"ok": True, "kind": body.kind, "hp": char.get("hp"), "max_hp": char.get("max_hp"), "world_time": lw.world_time, "revision": rev, "summary": summary}

    @router.post("/encounters/resolve")
    async def resolve_encounter_route(body: EncounterResolveBody, request: Request):
        _check_invite_token(request)
        if body.mode not in ("narrative", "structured"):
            raise HTTPException(status_code=400, detail="Encounter mode must be 'narrative' or 'structured'.")
        if body.outcome not in ("victory", "flee", "defeat"):
            raise HTTPException(status_code=400, detail="Encounter outcome must be 'victory', 'flee', or 'defeat'.")
        cid, wid = _active_ids()
        ruleset = _get_ruleset()
        char = _load_scoped_character() or {"name": "Adventurer", "level": 1, "hp": 20, "max_hp": 20, "xp": 0}
        gold, _ = _load_player()
        resolved_ids = list(_sget("resolved_encounters", []) or [])
        result, new_char, new_gold = resolve_encounter(
            encounter_id=body.encounter_id,
            mode=body.mode,  # type: ignore[arg-type]
            outcome=body.outcome,  # type: ignore[arg-type]
            character=char,
            inventory=inventory_engine,
            player_gold=gold,
            resolved_encounter_ids=resolved_ids,
            xp_reward=body.xp_reward,
            gold_reward=body.gold_reward,
            damage_on_fail=body.damage_on_fail,
            plot_armor=(ruleset.stakes == "plot_armor"),
        )
        if not result.already_resolved:
            _save_scoped_character(new_char, commit=False)
            _sset("player_gold", new_gold, commit=False)
            _sset("resolved_encounters", resolved_ids, commit=False)
            _record_scoped_event("encounter", f"Encounter {body.outcome}: {body.encounter_id}", f"XP +{result.xp_awarded}, Gold +{result.gold_awarded}, Damage {result.damage_taken}", result.model_dump(), commit=False)
            rev = bump_revision(db, cid, wid, commit=True)
            gov_summary = await _run_governance_after_commit(
                event_id=f"WEV-ENC-{body.encounter_id}",
                kind="player_action",
                title=f"Encounter {body.outcome}: {body.encounter_id}",
                detail=f"XP +{result.xp_awarded}, Gold +{result.gold_awarded}",
                affected_entities=[body.encounter_id],
                source="encounter",
                discoverable=True,
            )
            rev = _get_session_rec().revision
        else:
            rev = _get_session_rec().revision
            gov_summary = {"skipped": "already_resolved"}
        return {"result": result.model_dump(), "player_gold": new_gold, "revision": rev, "governance": gov_summary}

    @router.post("/showcase/seed")
    async def seed_showcase_route(request: Request):
        _check_invite_token(request)
        from core.showcase import seed_saltwind_showcase
        cid, wid = _active_ids()
        info = seed_saltwind_showcase(db, cid, wid)
        rev = bump_revision(db, cid, wid, commit=True)
        return {**info, "revision": rev}

    # ── P4: Staged World Genesis & Compiler (DND-023 – DND-030) ──────────────

    @router.post("/genesis/run")
    async def genesis_run_route(body: GenesisRunBody, request: Request):
        _check_invite_token(request)
        from core.world_compiler import compile_blueprint_to_session
        from core.world_genesis import run_staged_genesis

        if not (body.concept or "").strip():
            raise HTTPException(status_code=400, detail="World concept is required.")
        if body.profile not in ("compact", "standard", "expansive"):
            raise HTTPException(status_code=400, detail="Profile must be 'compact', 'standard', or 'expansive'.")

        try:
            blueprint, run_state = run_staged_genesis(
                concept=body.concept.strip(),
                style=body.style.strip(),
                seed=body.seed,
                profile=body.profile,  # type: ignore[arg-type]
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"World genesis failed: {exc}") from exc

        compiled_info = None
        if body.compile:
            cid = slug_id(body.campaign_id or _active_ids()[0])
            wid = slug_id(body.world_id or blueprint.world_id)
            try:
                compiled_info = compile_blueprint_to_session(
                    db,
                    blueprint,
                    campaign_id=cid,
                    world_id=wid,
                    allow_overwrite=body.allow_overwrite,
                )
            except FileExistsError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if body.activate:
                set_active_session(db, cid, wid, label=blueprint.name)
                _switch_scope(cid, wid)

        return {
            "completed_stages": run_state.completed_stages,
            "live_calls_used": run_state.live_calls_used,
            "summary": blueprint.safe_summary(),
            "compiled": compiled_info,
        }

    @router.get("/genesis/blueprint")
    async def get_genesis_blueprint(request: Request, include_private: bool = False):
        if include_private:
            _check_invite_token(request)
        from core.world_blueprint import WorldBlueprint

        cid, wid = _active_ids()
        raw = scoped_get(db, cid, wid, "world_blueprint", None)
        if not isinstance(raw, dict):
            return {"blueprint": None}
        bp = WorldBlueprint.model_validate(raw)
        return {"blueprint": bp.model_dump() if include_private else bp.safe_summary()}

    # ── P5: World Emergence (DND-031 – DND-038) ──────────────────────────────

    @router.post("/emergence/history")
    async def run_preplay_history_route(body: PreplayHistoryBody, request: Request):
        _check_invite_token(request)
        from core.world_blueprint import WorldBlueprint
        from core.world_emergence import simulate_preplay_history

        cid, wid = _active_ids()
        raw = scoped_get(db, cid, wid, "world_blueprint", None)
        if not isinstance(raw, dict):
            raise HTTPException(status_code=404, detail="No WorldBlueprint found in active session.")
        bp = WorldBlueprint.model_validate(raw)
        result = simulate_preplay_history(bp, epochs=body.epochs, seed=body.seed)
        scoped_set(db, cid, wid, "preplay_history", result.model_dump())
        return result.model_dump()

    @router.post("/emergence/materialize")
    async def materialize_location_route(body: MaterializeBody, request: Request):
        _check_invite_token(request)
        from core.world_blueprint import WorldBlueprint
        from core.world_emergence import MaterializationManifest, materialize_location_detail

        cid, wid = _active_ids()
        raw_bp = scoped_get(db, cid, wid, "world_blueprint", None)
        if not isinstance(raw_bp, dict):
            raise HTTPException(status_code=404, detail="No WorldBlueprint found in active session.")
        bp = WorldBlueprint.model_validate(raw_bp)
        raw_m = scoped_get(db, cid, wid, "materialization_manifest", None)
        manifest = MaterializationManifest.model_validate(raw_m) if isinstance(raw_m, dict) else MaterializationManifest()
        try:
            detail = materialize_location_detail(bp, manifest, body.location_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        from core.governance.integration import load_switches
        from core.governance.jurisdiction import CreativeJurisdictionGuard

        switches = load_switches(db, cid, wid)
        jurisdiction_status = "bypassed"
        if switches.use_creative_jurisdiction:
            j_ok, j_msg, _ = CreativeJurisdictionGuard().materialize(
                db,
                cid,
                wid,
                entity_id=body.location_id,
                new_facts={"child_ids": list(detail.child_ids), "features": list(detail.features)},
                target_tier="established",
            )
            if not j_ok:
                raise HTTPException(status_code=409, detail=j_msg)
            jurisdiction_status = j_msg
        scoped_set(db, cid, wid, "materialization_manifest", manifest.model_dump(), commit=False)
        scoped_set(db, cid, wid, "world_blueprint", bp.model_dump(), commit=True)
        out = detail.model_dump()
        out["jurisdiction"] = jurisdiction_status
        return out

    # Local-first NOESIS Asset Workshop. All record and binary routes use the
    # existing invite guard and the active campaign/world discovery projection.
    from core import artwork
    from core.starter_artwork import bundled_asset
    from core.database import ArtworkBlob, ArtworkLibraryEntry

    def _art_profiles():
        cid, wid = _active_ids()
        view = _player_view_payload()
        # Prefer authoritative scoped inventory over the shared runtime engine.
        view["inventory"] = {"items": _sget("inventory_items", []) or []}
        profiles = artwork.visual_profiles(view, scoped_get(db, cid, wid, "world_blueprint", None),
                                           scoped_get(db, cid, wid, "living_world", None))
        if (_sget("starter_run", {}) or {}).get("starter_id") == "open_road":
            # Only merchants actually present in the current scene are visible.
            for merchant in load_merchants(db, cid, wid).values():
                if merchant.location == view["current_location"]:
                    profiles.append(artwork.VisualProfile(entity_id=merchant.merchant_id, kind="npc",
                        name=merchant.name, appearance="Local merchant", aspect_ratio="3:4",
                        art_direction="Grounded coastal fantasy", priority=90))
        return profiles

    def _bundled_art(profile):
        return bundled_asset(profile, (_sget("starter_run", {}) or {}).get("starter_id"))

    def _art_digest(profile, records):
        record = records.get(profile.key)
        if record and record.current:
            return record.current
        default = _bundled_art(profile)
        return default[1] if default else None

    def _public_art_record(record):
        result = artwork.public_record(record)
        if not record.current:
            default = _bundled_art(record.profile)
            if default:
                result.update(status="ready", digest=default[1], bundled=True)
        return result

    def _art_scope(campaign_id: str, world_id: str):
        if (campaign_id, world_id) != _active_ids():
            raise HTTPException(409, "Active world changed; refresh the workshop.")
        return campaign_id, world_id

    def _artwork_payload():
        cid, wid = _active_ids()
        records = artwork.load_registry(db, cid, wid)
        profiles = _art_profiles()
        artwork.sync_registry(records, profiles)
        return {"campaign_id": cid, "world_id": wid, "provider": "manual",
                "entities": [_public_art_record(records[p.key]) for p in profiles],
                "library": artwork.library_entries(db, cid)}

    def _art_record(cid: str, wid: str, entity_key: str):
        profiles = _art_profiles()
        if entity_key not in {p.key for p in profiles}:
            raise HTTPException(404, "Entity is not currently known to the player.")
        records = artwork.load_registry(db, cid, wid)
        artwork.sync_registry(records, profiles)
        return records, records[entity_key]

    @router.get("/assets/workshop")
    async def artwork_workshop(request: Request):
        _check_invite_token(request)
        return _artwork_payload()

    @router.post("/assets/sync")
    async def artwork_sync(request: Request, campaign_id: str, world_id: str):
        _check_invite_token(request)
        cid, wid = _art_scope(campaign_id, world_id)
        records = artwork.load_registry(db, cid, wid)
        if artwork.sync_registry(records, _art_profiles()):
            artwork.save_registry(db, cid, wid, records)
        return _artwork_payload()

    @router.post("/assets/import")
    async def artwork_import(request: Request, campaign_id: str, world_id: str,
                             entity_key: str, file: UploadFile = File(...)):
        _check_invite_token(request)
        cid, wid = _art_scope(campaign_id, world_id)
        data = await file.read(artwork.MAX_UPLOAD + 1)
        await file.close()
        _art_scope(cid, wid)
        records, record = _art_record(cid, wid, entity_key)
        try:
            blob = artwork.ingest_image(db, data)
            artwork.attach(record, blob.digest, "manual")
            artwork.save_registry(db, cid, wid, records)
        except ValueError as exc:
            db.rollback()
            raise HTTPException(400, str(exc)) from exc
        return artwork.public_record(record)

    @router.post("/assets/library/import")
    async def artwork_library_import(request: Request, campaign_id: str, world_id: str,
                                     name: str, kind: str, file: UploadFile = File(...)):
        _check_invite_token(request)
        cid, wid = _art_scope(campaign_id, world_id)
        data = await file.read(artwork.MAX_UPLOAD + 1)
        await file.close()
        _art_scope(cid, wid)
        try:
            blob = artwork.ingest_image(db, data)
            entry = artwork.add_library_entry(db, cid, name, kind, blob.digest)
            db.commit()
        except ValueError as exc:
            db.rollback()
            raise HTTPException(400, str(exc)) from exc
        return entry

    @router.post("/assets/assign")
    async def artwork_assign(request: Request, campaign_id: str, world_id: str,
                             entity_key: str, library_id: str):
        _check_invite_token(request)
        cid, wid = _art_scope(campaign_id, world_id)
        records, record = _art_record(cid, wid, entity_key)
        entry = db.query(ArtworkLibraryEntry).filter_by(id=library_id, campaign_id=cid).first()
        if entry is None:
            raise HTTPException(404, "Library artwork not found.")
        if entry.kind != record.profile.kind:
            raise HTTPException(400, "Library artwork kind does not match entity kind.")
        artwork.attach(record, entry.digest, "library")
        artwork.save_registry(db, cid, wid, records)
        return artwork.public_record(record)

    @router.get("/assets/image/{digest}")
    async def artwork_image(digest: str, request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        profiles = _art_profiles()
        known = {p.key for p in profiles}
        records = artwork.load_registry(db, cid, wid)
        allowed = any(v.digest == digest for k, r in records.items() if k in known for v in r.versions)
        allowed = allowed or db.query(ArtworkLibraryEntry).filter_by(campaign_id=cid, digest=digest).first() is not None
        blob = db.get(ArtworkBlob, digest) if allowed else None
        if blob is None:
            for profile in profiles:
                default = _bundled_art(profile)
                if default and default[1] == digest:
                    path = default[0]
                    return Response(content=path.read_bytes(),
                        media_type="image/png" if path.suffix == ".png" else "image/jpeg",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
            raise HTTPException(404, "Artwork not found.")
        return Response(content=blob.content, media_type=blob.media_type,
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    @router.get("/assets/scene")
    async def artwork_scene(request: Request):
        _check_invite_token(request)
        cid, wid = _active_ids()
        _, location = _load_player()
        records = artwork.load_registry(db, cid, wid)
        profile = next((p for p in _art_profiles() if p.kind == "location" and p.name.casefold() == location.casefold()), None)
        return {"location": location, "digest": _art_digest(profile, records) if profile else None}

    # ── Governed Agent Status & Switches (P6–P9, switch-gated, zero live calls) ──

    @router.get("/governance/status")
    async def governance_status(request: Request):
        from core.governance.integration import NoesisGovernanceRuntime, load_switches

        _check_invite_token(request)
        cid, wid = _active_ids()
        rt = NoesisGovernanceRuntime(switches=load_switches(db, cid, wid))
        return rt.status_report(db, cid, wid)

    @router.post("/governance/switches")
    async def governance_update_switches(request: Request):
        from core.governance.integration import NoesisGovernanceRuntime, save_switches
        from core.governance.switches import GovernanceSwitches

        _check_invite_token(request)
        cid, wid = _active_ids()
        body = await request.json()
        try:
            switches = GovernanceSwitches.model_validate(body)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        save_switches(db, cid, wid, switches, commit=True)
        rt = NoesisGovernanceRuntime(switches=switches)
        return rt.status_report(db, cid, wid)

    # ── Hidden Diagnostics Analytics & Trace Timeline (invite-token guarded) ──

    @router.get("/diagnostics/analytics")
    async def diagnostics_analytics(request: Request, limit: int = 60, window: str = "7d", bucket: str = "hour"):
        from core.diagnostics import resolve_diagnostics_db_path, trace_store
        from core.governance.gateway import load_outbox, load_receipts
        from core.governance.integration import NoesisGovernanceRuntime, load_switches
        from core.governance.scheduler import load_jobs

        _check_diagnostics_access(request)
        cid, wid = _active_ids()
        get_calls = getattr(llm_router, "get_call_log", None)
        mem_calls = list(get_calls()) if callable(get_calls) else []
        persisted_calls = trace_store.load_persisted_llm_calls(limit=60)
        calls_out = persisted_calls if persisted_calls else list(reversed(mem_calls[-60:]))
        receipts = load_receipts(db, cid, wid)
        outbox = load_outbox(db, cid, wid)
        jobs = load_jobs(db, cid, wid)
        switches = load_switches(db, cid, wid)
        rt = NoesisGovernanceRuntime(switches=switches)
        return {
            "ok": True,
            "campaign_id": cid,
            "world_id": wid,
            "diagnostics_db": str(resolve_diagnostics_db_path()),
            "analytics": trace_store.analytics_snapshot(mem_calls, window=window, bucket=bucket),
            "traces": trace_store.list_traces(limit=limit),
            "llm_calls": calls_out,
            "llm_status": llm_router.status(),
            "governance": {
                **rt.status_report(db, cid, wid),
                "receipts_total": len(receipts),
                "receipts_committed": sum(1 for r in receipts.values() if r.status == "committed"),
                "receipts_rejected": sum(1 for r in receipts.values() if r.status in ("rejected", "stale", "conflict", "failed")),
                "outbox_pending": sum(1 for e in outbox if e.status == "pending"),
                "outbox_failed": sum(1 for e in outbox if e.status == "failed"),
                "outbox_projected": sum(1 for e in outbox if e.status == "projected"),
                "jobs_deferred": sum(1 for j in jobs if j.status == "deferred"),
                "jobs_shadow": sum(1 for j in jobs if j.status == "shadow_logged"),
                "recent_rejections": [
                    {
                        "proposal_id": r.proposal_id,
                        "role": r.role,
                        "command": r.command,
                        "status": r.status,
                        "reason": r.reason,
                    }
                    for r in list(receipts.values())[-12:]
                    if r.status != "committed"
                ],
            },
        }

    @router.post("/diagnostics/clear")
    async def diagnostics_clear(request: Request):
        from core.diagnostics import trace_store

        _check_diagnostics_access(request)
        cleared = trace_store.clear()
        return {"cleared": cleared}

    @router.get("/diagnostics/system")
    async def diagnostics_system(request: Request):
        """Full read-only diagnostics snapshot: DBs, KG stats, runtime, services, API routes, agents."""
        import asyncio
        import os
        import platform
        import sqlite3
        import sys
        import httpx

        from core.database import resolve_database_url
        from core.diagnostics import resolve_diagnostics_db_path
        from core.governance.cognition import load_cognition_profiles
        from core.governance.gateway import load_outbox, load_receipts
        from core.governance.integration import load_switches
        from core.governance.requests import load_requests
        from core.governance.scheduler import load_jobs

        _check_diagnostics_access(request)
        cid, wid = _active_ids()
        rec = _get_session_rec()
        switches = load_switches(db, cid, wid)

        def _sqlite_info(path_str: str, tables: list[str]) -> dict[str, Any]:
            from pathlib import Path

            p = Path(path_str)
            info: dict[str, Any] = {
                "path": str(p),
                "exists": p.exists(),
                "size_mb": round(p.stat().st_size / 1e6, 3) if p.exists() else 0.0,
                "journal_mode": "unknown",
                "tables": {},
            }
            if not p.exists():
                return info
            try:
                conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=1.5)
                try:
                    info["journal_mode"] = str(conn.execute("PRAGMA journal_mode").fetchone()[0])
                    for tbl in tables:
                        try:
                            info["tables"][tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
                        except Exception:
                            info["tables"][tbl] = None
                finally:
                    conn.close()
            except Exception as exc:
                info["error"] = f"{type(exc).__name__}: {exc}"
            return info

        db_url = resolve_database_url()
        state_db_path = db_url.replace("sqlite:///", "") if db_url.startswith("sqlite:///") else db_url
        diag_db_path = str(resolve_diagnostics_db_path())
        kgk_db_path = str(memory_hub.kgk_db_path)

        state_info = _sqlite_info(state_db_path, ["campaign_state", "conversation_log"])
        kgk_info = _sqlite_info(kgk_db_path, ["entities", "statements", "events"])
        diag_info = _sqlite_info(diag_db_path, ["diagnostic_traces", "diagnostic_llm_calls"])

        async def _probe(url: str) -> dict[str, Any]:
            try:
                async with httpx.AsyncClient(timeout=1.0) as client:
                    resp = await client.get(url)
                    return {"url": url, "ok": resp.status_code < 500, "status": resp.status_code}
            except Exception as exc:
                return {"url": url, "ok": False, "error": type(exc).__name__}

        qdrant_url = os.getenv("QDRANT_URL", "http://127.0.0.1:6335").rstrip("/")
        dec_url = os.getenv("DECIDE_URL", "http://127.0.0.1:8090").rstrip("/")
        emb_url = os.getenv("EMBED_URL", "http://127.0.0.1:8801/v1").rstrip("/")
        rrk_url = os.getenv("RERANK_URL", "http://127.0.0.1:8804/v1").rstrip("/")
        dec_s, emb_s, rrk_s, qdr_s = await asyncio.gather(
            _probe(f"{dec_url}/health"),
            _probe(f"{emb_url}/models"),
            _probe(f"{rrk_url}/models"),
            _probe(f"{qdrant_url}/collections"),
        )

        receipts = list(load_receipts(db, cid, wid).values())
        outbox = load_outbox(db, cid, wid)
        jobs = load_jobs(db, cid, wid)
        reqs = load_requests(db, cid, wid)
        profiles = load_cognition_profiles(db, cid, wid)
        lw = load_living_world(db, cid, wid)

        api_routes = []
        for rt_obj in router.routes:
            path = getattr(rt_obj, "path", "")
            methods = sorted(m for m in (getattr(rt_obj, "methods", None) or set()) if m not in ("HEAD", "OPTIONS"))
            if path and methods:
                api_routes.append({"methods": methods, "path": f"/api/v2{path}", "name": getattr(rt_obj, "name", "")})
        api_routes.sort(key=lambda r: r["path"])

        kg_stats = {}
        try:
            kg_stats = get_kg_stats(memory_hub.graph_path)
        except Exception as exc:
            kg_stats = {"error": str(exc)}

        return {
            "ok": True,
            "runtime": {
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "pid": os.getpid(),
                "campaign_id": cid,
                "world_id": wid,
                "revision": rec.revision,
                "branch_generation": rec.branch_generation,
                "world_time": lw.world_time,
                "ruleset": _get_ruleset().id,
                "clocks_count": len(_load_scoped_clocks()),
                "lore_count": len(load_lore_entries(db)),
                "npc_count": len(lw.npc_actors),
                "faction_count": len(lw.faction_states),
                "quest_count": len(lw.quest_records),
                "route_count": len(api_routes),
                "llm_status": llm_router.status(),
            },
            "services": {
                "decision": dec_s,
                "embeddings": emb_s,
                "reranker": rrk_s,
                "qdrant": qdr_s,
            },
            "databases": {
                "state_db": state_info,
                "kgk_db": {
                    **kgk_info,
                    "graph_json_mb": round(memory_hub.graph_path.stat().st_size / 1e6, 3) if memory_hub.graph_path.exists() else 0.0,
                    "collection": memory_hub.collection_name,
                },
                "diagnostics_db": diag_info,
            },
            "kg_stats": kg_stats,
            "agents": {
                "switches": switches.model_dump(),
                "receipts": [r.model_dump() for r in receipts[-40:]][::-1],
                "outbox": [e.model_dump() for e in outbox[-40:]][::-1],
                "jobs": [j.model_dump(exclude={"event_snapshot"}) for j in jobs[-40:]][::-1],
                "requests": [rq.model_dump() for rq in reqs[-30:]][::-1],
                "actors": [
                    {
                        "actor_id": p.actor_id,
                        "kind": p.kind,
                        "tier": p.tier,
                        "goals": p.active_goals,
                        "belief_count": len(p.beliefs.claims),
                        "current_beliefs": sum(1 for c in p.beliefs.claims if c.is_current),
                        "dispositions": p.dispositions,
                        "needs": p.needs,
                    }
                    for p in profiles.values()
                ],
            },
            "api_routes": api_routes,
        }

    return router
