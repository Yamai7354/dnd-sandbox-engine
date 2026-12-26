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
from core.ruleset import (
    PRESET_RULESETS,
    RuleSet,
    apply_rule_patch,
    get_preset_ruleset,
    roll_check,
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
    roll_check: bool = False
    auto_roll: bool = False
    modifier: int = 0
    dc: int | None = None
    advantage: str | None = None
    roll_result: dict[str, Any] | None = None
    memory_snippets: list[str] = []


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
    apply_ruleset: bool = True


class StartStoryBody(BaseModel):
    world_idea: str = ""
    player_id: str = "player_1"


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


def build_v2_router(*, db, llm_router, inventory_engine) -> APIRouter:
    router = APIRouter(prefix="/api/v2", tags=["v2"])
    pipeline = DMPipelineV2(
        llm_router=llm_router,
        decision_client=DecisionClient(),
        embed_client=EmbeddingClient(),
        rerank_client=RerankClient(),
    )
    speech = SpeechService()
    memory_hub = CampaignMemoryHub(os.getenv("DND_CAMPAIGN_ID", "default"))
    campaign_scope = memory_hub.issue_campaign(os.getenv("DND_WORLD_ID", "default"))
    _catalog_cache: list[str] = []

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
        raw = _load(db, _RULESET_KEY)
        if isinstance(raw, dict):
            try:
                return RuleSet.model_validate(raw)
            except Exception:
                pass
        return get_preset_ruleset("dnd_5e_lite")

    def _save_ruleset(rs: RuleSet) -> RuleSet:
        _upsert(db, _RULESET_KEY, rs.model_dump())
        return rs

    def _load_player() -> tuple[int, str]:
        return int(_load(db, "player_gold", 0) or 0), str(_load(db, "player_location", "Starting Area") or "Starting Area")

    def _snapshot(player_id: str = "player_1") -> str:
        char = load_character(db)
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
            clocks=load_clocks(db),
            mechanic_events=load_mechanic_events(db),
            player_id=player_id,
        )

    # ── RuleSets ─────────────────────────────────────────────────────────────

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
        push_undo_snapshot(db, "RuleSet change", {_RULESET_KEY: current.model_dump()})
        updated = apply_rule_patch(current, body)
        _save_ruleset(updated)
        record_mechanic_event(db, "rule_change", f"Rules Updated: {updated.name}", f"Core: {updated.core_roll}, stakes: {updated.stakes}", body)
        return updated.model_dump()

    @router.post("/ruleset/propose")
    async def propose_ruleset_patch(body: ProposePatchBody, request: Request):
        _check_invite_token(request)
        current = _get_ruleset()
        patch = await pipeline.propose_rule_patch(body.request, current)
        preview = apply_rule_patch(current, patch)
        return {"patch": patch, "preview": preview.model_dump()}

    # ── Server-Side Dice / Check Resolver ────────────────────────────────────

    @router.post("/roll")
    async def perform_roll(body: RollBody, request: Request):
        _check_invite_token(request)
        adv = body.advantage if body.advantage in ("advantage", "disadvantage") else None
        outcome = roll_check(_get_ruleset(), modifier=body.modifier, dc=body.dc, advantage=adv)
        record_mechanic_event(db, "dice_roll", body.label, outcome.summary, outcome.model_dump())
        return outcome.model_dump()

    # ── Character Creation ───────────────────────────────────────────────────

    @router.get("/character")
    async def get_character():
        char = load_character(db)
        return {"character": char}

    @router.get("/character/archetypes")
    async def list_character_archetypes():
        return {"archetypes": load_catalog_archetypes(memory_hub.graph_path)}

    @router.post("/character")
    async def save_player_character(char: PlayerCharacter, request: Request):
        _check_invite_token(request)
        char.dead = char.hp <= 0
        save_character(db, char.model_dump())
        edges = char.to_kg_edges(world_id=campaign_scope.world_id)
        if edges:
            memory_hub.ingest_contract_edges(
                edges,
                export_namespaces=campaign_scope.visible_namespaces(),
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
            save_character(db, char.model_dump())
            edges = char.to_kg_edges(world_id=campaign_scope.world_id)
            if edges:
                memory_hub.ingest_contract_edges(
                    edges,
                    export_namespaces=campaign_scope.visible_namespaces(),
                )
        return {"character": char.model_dump()}

    # ── Dynamic Clocks ───────────────────────────────────────────────────────

    @router.get("/clocks")
    async def list_clocks():
        return {"clocks": [c.model_dump() for c in load_clocks(db)]}

    @router.post("/clocks")
    async def create_clock(clock: DynamicClock, request: Request):
        _check_invite_token(request)
        clocks = load_clocks(db)
        clocks.append(clock)
        save_clocks(db, clocks)
        return clock.model_dump()

    @router.post("/clocks/{clock_id}/tick")
    async def tick_clock(clock_id: str, body: TickBody, request: Request):
        _check_invite_token(request)
        clocks = load_clocks(db)
        for c in clocks:
            if c.id == clock_id:
                just_triggered = c.tick(body.amount)
                save_clocks(db, clocks)
                if just_triggered:
                    record_mechanic_event(
                        db,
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
        clocks = [c for c in load_clocks(db) if c.id != clock_id]
        save_clocks(db, clocks)
        return {"ok": True}

    # ── Streaming DM Pipeline v2 ─────────────────────────────────────────────

    @router.post("/dm/turn/stream")
    async def dm_turn_stream(body: StreamTurnBody, request: Request):
        _check_invite_token(request)
        ruleset = _get_ruleset()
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
        def _ensure_vitals(*, reset: bool = False) -> dict[str, Any]:
            char = load_character(db) or {"name": "Adventurer", "level": 1, "ac": 12}
            max_hp = int(char.get("max_hp") or 20)
            if reset or char.get("hp") is None:
                char["max_hp"] = max_hp
                char["hp"] = max_hp
                char["dead"] = False
                save_character(db, char)
            return char

        vitals = _ensure_vitals()
        if vitals.get("dead") and ruleset.stakes != "plot_armor":
            raise HTTPException(status_code=409, detail="Character is dead. Click Start Story to begin a new run.")

        roll_outcome = None
        damage_taken = 0
        player_dead = False
        if should_roll:
            adv = (
                body.advantage
                if body.advantage in ("advantage", "disadvantage")
                else assessment.get("advantage")
            )
            dc = body.dc if body.dc is not None else ruleset.difficulty_bands.get(assessment["difficulty"])

            # Pause and ask the player to roll instead of rolling automatically!
            if not body.roll_check and body.roll_result is None and not body.auto_roll:
                async def _roll_prompt_sse():
                    yield f"data: {json.dumps({'type': 'roll_required', 'intent': intent, 'label': f'{intent.title()} Check', 'dc': dc, 'difficulty': assessment['difficulty'], 'advantage': adv, 'modifier': body.modifier, 'message': body.message})}\n\n"
                return StreamingResponse(_roll_prompt_sse(), media_type="text/event-stream")

            if body.roll_result is not None:
                from core.ruleset import RollOutcome
                roll_outcome = RollOutcome.model_validate(body.roll_result)
            else:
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
                    new_hp = max(0, int(vitals.get("hp", 20)) - damage_taken)
                    vitals["hp"] = new_hp
                    vitals["dead"] = new_hp <= 0
                    player_dead = vitals["dead"]
                    save_character(db, vitals)
                    dmg_note = (
                        f" — TOOK {damage_taken} DAMAGE ({severity}, HP {new_hp}/{vitals['max_hp']})"
                        + (" — PLAYER DIED! Narrate defeat honestly." if player_dead else "")
                    )
                    roll_outcome = roll_outcome.model_copy(update={"summary": roll_outcome.summary + dmg_note})
                    record_mechanic_event(
                        db,
                        "damage",
                        f"Took {damage_taken} damage ({severity})",
                        dmg_note,
                        {"hp": new_hp, "max_hp": vitals["max_hp"], "severity": severity},
                    )
            record_mechanic_event(db, "dice_roll", f"{intent.title()} Check", roll_outcome.summary, roll_outcome.model_dump())

        push_undo_snapshot(
            db,
            f"Turn: {body.message[:40]}",
            {"clocks": [c.model_dump() for c in load_clocks(db)]},
        )
        query_vecs = await pipeline.embed.embed([body.message])
        semantic_snippets = (
            campaign_scope.search_semantic(query_vecs[0], top_k=8)
            if query_vecs and query_vecs[0]
            else []
        )
        # Single merged :8804 rerank call (pinned lore always kept)
        all_lore = load_lore_entries(db)
        pinned_lore = [e.to_snippet() for e in all_lore if e.pinned]
        candidate_lore = [e.to_snippet() for e in all_lore if not e.pinned]
        # #5 Catalog monster/item/spell rerank hint for tactical/gear turns
        catalog_hints: list[str] = []
        if intent in ("combat", "use_item", "cast", "investigate"):
            cat_labels = _load_catalog_labels()
            if cat_labels:
                # Sample up to 60 labels matching quick tokens, or first 60 when small
                low_msg = body.message.lower()
                matched = [c for c in cat_labels if any(w in c.lower() for w in low_msg.split() if len(w) > 3)]
                pool = matched[:40] if matched else cat_labels[:40]
                catalog_hints = await pipeline.rerank_list(body.message, pool, top_n=3)

        kgk_snippets = campaign_scope.recall_recent(limit=8)
        combined_snippets: list[str] = []
        for s in candidate_lore + list(body.memory_snippets) + semantic_snippets + kgk_snippets + catalog_hints:
            if s and s not in combined_snippets and s not in pinned_lore:
                combined_snippets.append(s)
        reranked = await pipeline.rerank_context(body.message, combined_snippets, top_n=6)
        recalled = pinned_lore + reranked
        recent = get_recent_history(db, limit=10)
        history_text = "\n".join(f"{m.role}: {m.content}" for m in recent)
        snapshot = _snapshot(player_id=body.player_id)
        _, current_loc = _load_player()
        director_notes = load_director_notes(db)
        # #4 Prune chapter digests via :8804 when a campaign grows long
        pruned_notes = director_notes
        if director_notes is not None and len(director_notes.chapter_summaries) > 4:
            kept_chapters = await pipeline.rerank_list(
                body.message, director_notes.chapter_summaries, top_n=4
            )
            pruned_notes = director_notes.model_copy(update={"chapter_summaries": kept_chapters})

        # Unified locality-first context from KGK instead of dumping 16 KB of director_notes
        local_ctx = campaign_scope.recall_local_world_context(current_loc, body.message)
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
        # Mandatory catastrophe directive for any completed clock!
        triggered_clocks = [c for c in load_clocks(db) if c.completed]
        if triggered_clocks:
            cat_lines = "\n".join(
                f"- {c.label}: {c.consequence or 'The threat strikes immediately and irreversibly!'}"
                for c in triggered_clocks[:3]
            )
            director_text = (
                "### MANDATORY CATASTROPHE — RESOLVE RIGHT NOW (IRREVERSIBLE)\n"
                "These clocks just FILLED. They happen ON SCREEN this turn with real lasting loss:\n"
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

        # Dynamic Decision-picked steering nudge (replaces bloated static prompt rules)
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
                "intent": intent,
                "scene_mood": scene_mood,
                "roll": roll_outcome.model_dump() if roll_outcome else None,
                "hp": vitals.get("hp"),
                "max_hp": vitals.get("max_hp"),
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
                    yield f"data: {json.dumps({'type': 'token', 'text': tok})}\n\n"
            except Exception as exc:
                yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
                return

            full_reply = "".join(collected).strip()
            add_chat_message(db, "user", body.message)
            add_chat_message(db, "assistant", full_reply)

            # Local Decision (:8090) handles clock ticking + location changes every turn
            clocks = load_clocks(db)
            ticked_ids = await pipeline.evaluate_clock_ticks(
                clocks, player_input=body.message, dm_reply=full_reply
            )
            if ticked_ids:
                changed = False
                for c in clocks:
                    if c.id in ticked_ids and not c.completed:
                        just_triggered = c.tick(1)
                        changed = True
                        if just_triggered:
                            record_mechanic_event(
                                db,
                                "clock_triggered",
                                f"Clock Filled: {c.label}",
                                c.consequence or f"{c.label} reached {c.filled}/{c.segments}.",
                                c.model_dump(),
                            )
                if changed:
                    save_clocks(db, clocks)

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
                _upsert(db, "player_location", new_loc)

            # #3 Automatic faction trust shift via local Decision (:8090)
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
                            record_mechanic_event(
                                db,
                                "faction_standing",
                                f"{fac.name}: {shift}",
                                f"Standing shifted by {delta:+d} (now {fac.standing})",
                                {"faction": fac.name, "standing": fac.standing},
                            )

            prev_dm = next((m.content for m in reversed(recent) if m.role == "assistant"), "")
            stalling = await pipeline.check_is_stalling(
                prev_dm_reply=prev_dm,
                latest_dm_reply=full_reply,
            )

            director_updated = False
            if active_director is not None:
                active_director.turn_counter += 1
                # Use quiet turns & stalling beats to pivot/plan off-screen
                if stalling or is_quiet_turn or story_shifted or should_replan_director(active_director, intent=intent):
                    try:
                        all_refl = campaign_scope.recall_episodes_for_reflection(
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
                save_director_notes(db, active_director)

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
            if proposal.promote and proposal.episode is not None:
                campaign_scope.record_episode(proposal.episode)
                texts = [rec.text for rec in proposal.episode.channels]
                vecs = await pipeline.embed.embed(texts)
                if vecs and len(vecs) == len(proposal.episode.channels):
                    for rec, vec in zip(proposal.episode.channels, vecs):
                        if vec:
                            campaign_scope.upsert_vector(
                                entity_id=rec.record_id,
                                vector=vec,
                                text=rec.text,
                                model=pipeline.embed.model,
                                metadata=rec.to_embedding_payload(),
                            )

            chips = await pipeline.suggest_actions(full_reply, ruleset)
            yield f"data: {json.dumps({'type': 'done', 'text': full_reply, 'suggested_actions': chips, 'director_updated': director_updated, 'location': active_loc, 'clocks_ticked': ticked_ids, 'hp': vitals.get('hp'), 'max_hp': vitals.get('max_hp'), 'damage_taken': damage_taken, 'player_dead': player_dead, 'memory_promoted': proposal.promote, 'memory_reason': proposal.reason})}\n\n"

        return StreamingResponse(_sse(), media_type="text/event-stream")

    @router.post("/world/generate")
    async def world_generate(body: GenerateWorldBody, request: Request):
        _check_invite_token(request)
        world = await generate_full_world(
            llm_router,
            concept=body.concept,
            style=body.style,
            world_id=body.world_id,
        )
        if body.apply_ruleset:
            _save_ruleset(world.ruleset)
        save_director_notes(db, world.director_notes)
        if world.clocks:
            save_clocks(db, world.clocks)
        if world.director_notes.starting_location:
            _upsert(db, "player_location", world.director_notes.starting_location)
        if world.lore_entries:
            save_lore_entries(db, world.lore_entries)
        edges = world.to_kg_edges()
        if edges:
            memory_hub.ingest_contract_edges(
                edges,
                export_namespaces=campaign_scope.visible_namespaces(),
            )
        return {
            "world_id": world.world_id,
            "name": world.name,
            "genre": world.genre,
            "tagline": world.tagline,
            "use_srd_catalog": world.use_srd_catalog,
            "starting_location": world.director_notes.starting_location,
            "ruleset": world.ruleset.model_dump(),
            "clocks": [c.model_dump() for c in world.clocks],
            "lore_count": len(world.lore_entries),
            "custom_equipment": [x.model_dump() for x in world.custom_equipment],
            "custom_threats": [x.model_dump() for x in world.custom_threats],
        }

    # ── Save / Load / Reset ──────────────────────────────────────────────────

    _SAVES_KEY = "dm_save_slots"
    _SNAPSHOT_KEYS = (
        _RULESET_KEY,
        "dm_director_notes",
        "dynamic_clocks",
        "world_lorebook",
        "player_location",
        "character",
        "mechanic_events",
        "player_gold",
    )

    @router.get("/dm/saves")
    async def list_save_slots():
        slots = _load(db, _SAVES_KEY, {}) or {}
        summaries = [
            {
                "slot_id": sid,
                "name": s.get("name", sid),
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
        import time

        _check_invite_token(request)
        slots = dict(_load(db, _SAVES_KEY, {}) or {})
        sid = (body.slot_id or f"slot-{uuid.uuid4().hex[:8]}").strip()
        history = db.query(ConversationLog).order_by(ConversationLog.id.asc()).all()
        char = load_character(db) or {}
        _, loc = _load_player()
        snap_state = {k: _load(db, k) for k in _SNAPSHOT_KEYS}
        slots[sid] = {
            "name": body.name.strip() or sid,
            "ts": int(time.time()),
            "location": loc,
            "hp": char.get("hp"),
            "max_hp": char.get("max_hp"),
            "state": snap_state,
            "messages": [{"role": m.role, "content": m.content, "timestamp": m.timestamp} for m in history],
        }
        _upsert(db, _SAVES_KEY, slots)
        return {"slot_id": sid, "name": slots[sid]["name"], "message_count": len(slots[sid]["messages"])}

    @router.post("/dm/saves/{slot_id}/load")
    async def load_slot(slot_id: str, request: Request):
        _check_invite_token(request)
        slots = _load(db, _SAVES_KEY, {}) or {}
        slot = slots.get(slot_id)
        if not slot:
            raise HTTPException(status_code=404, detail=f"Save slot '{slot_id}' not found.")
        snap_state = slot.get("state") or {}
        for k in _SNAPSHOT_KEYS:
            if k in snap_state and snap_state[k] is not None:
                _upsert(db, k, snap_state[k])
        db.query(ConversationLog).delete()
        for m in slot.get("messages") or []:
            db.add(ConversationLog(role=m.get("role", "assistant"), content=m.get("content", ""), timestamp=m.get("timestamp")))
        db.commit()
        return {"ok": True, "slot_id": slot_id, "name": slot.get("name", slot_id)}

    @router.delete("/dm/saves/{slot_id}")
    async def delete_slot(slot_id: str, request: Request):
        _check_invite_token(request)
        slots = dict(_load(db, _SAVES_KEY, {}) or {})
        if slot_id not in slots:
            raise HTTPException(status_code=404, detail=f"Save slot '{slot_id}' not found.")
        slots.pop(slot_id, None)
        _upsert(db, _SAVES_KEY, slots)
        return {"ok": True, "deleted": slot_id}

    @router.post("/dm/reset")
    async def reset_campaign(body: ResetCampaignBody, request: Request):
        _check_invite_token(request)
        db.query(ConversationLog).delete()
        db.commit()
        for key in ("dm_director_notes", "dynamic_clocks", "mechanic_events", "turn_undo_log", "player_location"):
            _upsert(db, key, [] if key in ("dynamic_clocks", "mechanic_events", "turn_undo_log") else None)
        if body.clear_lore:
            _upsert(db, "world_lorebook", [])
        if body.clear_character:
            _upsert(db, "character", None)
        else:
            char = load_character(db)
            if isinstance(char, dict):
                max_hp = int(char.get("max_hp") or 20)
                char["hp"] = max_hp
                char["dead"] = False
                save_character(db, char)
        kg_removed = memory_hub.reset_campaign_and_world(world_id=campaign_scope.world_id)
        return {"ok": True, "kg_removed": kg_removed}

    @router.get("/dm/session")
    async def get_saved_session():
        """Return the saved chat history, location, and vitals so reloads resume seamlessly."""
        char = load_character(db) or {}
        _, loc = _load_player()
        history = get_recent_history(db, limit=60)
        messages = [
            {
                "role": "dm" if m.role == "assistant" else "user",
                "content": m.content,
            }
            for m in history
        ]
        max_hp = int(char.get("max_hp") or 20)
        hp = int(char.get("hp")) if char.get("hp") is not None else max_hp
        return {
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
        notes = load_director_notes(db)
        return {"notes": notes.model_dump() if notes else None}

    @router.get("/kg/stats")
    async def kg_stats():
        return get_kg_stats(memory_hub.graph_path)

    @router.get("/kg/view", response_class=HTMLResponse)
    async def kg_view(scope: str = "overview", limit: int = 300, q: str = ""):
        return HTMLResponse(render_kg_pyvis_html(memory_hub.graph_path, scope=scope, limit=limit, query=q))

    @router.get("/diagnostics")
    async def get_diagnostics(request: Request):
        """Read-only diagnostic snapshot of services, KGK/NetworkX, Director, and LLM routing."""
        import sqlite3
        import httpx

        _check_invite_token(request)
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
        ruleset = _get_ruleset()
        char = load_character(db) or {"name": "Adventurer", "level": 1, "ac": 12}
        char["max_hp"] = int(char.get("max_hp") or 20)
        char["hp"] = char["max_hp"]
        char["dead"] = False
        save_character(db, char)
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

        notes = load_director_notes(db)
        if notes is None or body.world_idea.strip():
            try:
                notes, starter_clocks = await generate_world_blueprint(
                    llm_router,
                    ruleset=ruleset,
                    world_idea=body.world_idea,
                    character_summary=char_summary,
                )
                save_director_notes(db, notes)
                if starter_clocks:
                    existing_clocks = load_clocks(db)
                    save_clocks(db, existing_clocks + starter_clocks)
                if notes.starting_location:
                    _upsert(db, "player_location", notes.starting_location)
                edges = director_notes_to_edges(notes, world_id=campaign_scope.world_id)
                if edges:
                    memory_hub.ingest_contract_edges(
                        edges,
                        export_namespaces=campaign_scope.visible_namespaces(),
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
            "Keep it short (2 brief, natural paragraphs), talk like a normal person, and leave it open — "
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
        add_chat_message(db, "assistant", text)
        campaign_scope.record_turn(
            player_id=body.player_id,
            player_input="[STORY_START]",
            dm_reply=text,
            intent="story_start",
            location=(notes.starting_location if notes else ""),
        )
        chips = await pipeline.suggest_actions(text, ruleset)
        return {
            "text": text,
            "suggested_actions": chips,
            "starting_location": notes.starting_location if notes else "",
            "hp": char["hp"],
            "max_hp": char["max_hp"],
            "player_dead": False,
        }

    @router.post("/dm/recap")
    async def dm_recap(request: Request):
        _check_invite_token(request)
        ruleset = _get_ruleset()
        recent = get_recent_history(db, limit=16)
        if not recent:
            return {"recap": "Your story hasn't begun yet. Start Session Zero or tell the DM where you begin."}
        history_text = "\n".join(f"{m.role}: {m.content}" for m in recent)
        char = load_character(db) or {}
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
        entry = pop_undo_snapshot(db)
        if not entry:
            raise HTTPException(status_code=404, detail="Nothing to undo.")
        state = entry.get("state") or {}
        if _RULESET_KEY in state:
            _upsert(db, _RULESET_KEY, state[_RULESET_KEY])
        if "clocks" in state:
            _upsert(db, "dynamic_clocks", state["clocks"])
        return {"undone": entry["label"], "ts": entry["ts"]}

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
        return {"entries": [e.model_dump() for e in load_lore_entries(db)]}

    @router.post("/lore")
    async def add_lore(entry: LoreEntry, request: Request):
        _check_invite_token(request)
        entries = load_lore_entries(db)
        entries.append(entry)
        save_lore_entries(db, entries)
        campaign_scope.record_lore(
            entry_id=entry.id,
            title=entry.title,
            content=entry.content,
            category=entry.category,
            keywords=entry.keywords,
        )
        vecs = await pipeline.embed.embed([entry.to_snippet()])
        if vecs and vecs[0]:
            campaign_scope.upsert_vector(
                entity_id=f"lore:{entry.id}",
                vector=vecs[0],
                text=entry.to_snippet(),
                model=pipeline.embed.model,
                metadata={"category": entry.category, "title": entry.title, "entry_id": entry.id},
            )
        return entry.model_dump()

    @router.post("/lore/import")
    async def import_lore(body: dict[str, Any], request: Request):
        _check_invite_token(request)
        raw = body.get("markdown") if "markdown" in body else body
        parsed = parse_lorebook_import(raw)
        if not parsed:
            raise HTTPException(status_code=400, detail="No valid lore entries found to import.")
        existing = load_lore_entries(db)
        existing.extend(parsed)
        save_lore_entries(db, existing)
        for entry in parsed:
            campaign_scope.record_lore(
                entry_id=entry.id,
                title=entry.title,
                content=entry.content,
                category=entry.category,
                keywords=entry.keywords,
            )
        vecs = await pipeline.embed.embed([e.to_snippet() for e in parsed])
        if vecs:
            for entry, vec in zip(parsed, vecs):
                if vec:
                    campaign_scope.upsert_vector(
                        entity_id=f"lore:{entry.id}",
                        vector=vec,
                        text=entry.to_snippet(),
                        model=pipeline.embed.model,
                        metadata={"category": entry.category, "title": entry.title, "entry_id": entry.id},
                    )
        return {"imported": len(parsed), "entries": [e.model_dump() for e in parsed]}

    @router.delete("/lore/{entry_id}")
    async def delete_lore(entry_id: str, request: Request):
        _check_invite_token(request)
        entries = [e for e in load_lore_entries(db) if e.id != entry_id]
        save_lore_entries(db, entries)
        return {"ok": True}

    # ── Campaign Export / Import ─────────────────────────────────────────────

    @router.get("/campaign/export")
    async def export_campaign(request: Request):
        _check_invite_token(request)
        gold, loc = _load_player()
        return {
            "version": 2,
            "ruleset": _get_ruleset().model_dump(),
            "character": load_character(db),
            "player": {"gold": gold, "location": loc},
            "clocks": [c.model_dump() for c in load_clocks(db)],
            "inventory": [i.model_dump() for i in inventory_engine.items],
        }

    @router.post("/campaign/import")
    async def import_campaign(bundle: dict[str, Any], request: Request):
        _check_invite_token(request)
        if "ruleset" in bundle:
            _save_ruleset(RuleSet.model_validate(bundle["ruleset"]))
        if "clocks" in bundle:
            save_clocks(db, [DynamicClock.model_validate(c) for c in bundle["clocks"]])
        if "character" in bundle and bundle["character"]:
            _upsert(db, "character_data", bundle["character"])
        return {"ok": True}

    return router
