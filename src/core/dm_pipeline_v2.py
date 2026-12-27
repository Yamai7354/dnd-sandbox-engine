"""Streaming DM Pipeline v2 — Decision gates, hybrid rerank, state-synced narration, and Helper tools."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from agent_runtime.contracts import RunContext, RunRequest

from .ai_clients import DecisionClient, EmbeddingClient, RerankClient
from .dm_context_pipeline import DM_PROVIDER_ORDER, build_dm_context_pipeline
from .llm_client import ModelRouter
from .ruleset import RollOutcome, RuleSet, format_rules_for_prompt

INTENT_OPTIONS = [
    "roleplay",
    "investigate",
    "persuade",
    "combat",
    "cast",
    "use_item",
    "travel",
    "rule_change",
    "ooc",
]
DIFFICULTY_OPTIONS = ["easy", "medium", "hard", "deadly"]
MOOD_OPTIONS = ["tense", "warm", "eerie", "urgent", "hushed", "combat"]
REPLY_MODE_OPTIONS = ["brief_answer", "conversation", "calm_beat", "consequence", "reveal"]
NPC_VOICE_OPTIONS = ["warm", "nervous", "blunt", "sarcastic", "tired", "eager", "guarded", "hostile"]

REPLY_MODE_HINTS: dict[str, str] = {
    "brief_answer": "Keep it brief and direct — answer what the player asked or checked, then stop.",
    "conversation": "Focus on natural dialogue and what this person actually wants right now.",
    "calm_beat": "Keep it short, plain, and unhurried. Give the scene room to breathe.",
    "consequence": "Deliver concrete fallout from the action/roll and move the scene forward.",
    "reveal": "Pay off the clue or secret clearly with fresh information.",
}


def _parse_json_object(raw: str) -> dict[str, Any]:
    """Extract the first JSON object from an LLM response."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}
    return {}


def _parse_json_list(raw: str) -> list[str]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except json.JSONDecodeError:
        start = text.find("[")
        end = text.rfind("]")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                if isinstance(parsed, list):
                    return [str(x).strip() for x in parsed if str(x).strip()]
            except json.JSONDecodeError:
                return []
    return []


class DMPipelineV2:
    """Orchestrates fast, grounded, state-synced DM turns using the shared inference stack."""

    def __init__(
        self,
        llm_router: ModelRouter,
        decision_client: DecisionClient | None = None,
        embed_client: EmbeddingClient | None = None,
        rerank_client: RerankClient | None = None,
    ) -> None:
        self.llm = llm_router
        self.decision = decision_client or DecisionClient()
        self.embed = embed_client or EmbeddingClient()
        self.rerank = rerank_client or RerankClient()
        self.context_pipeline = build_dm_context_pipeline()

    async def classify_intent(self, player_input: str) -> str:
        """Fast typed intent classification via the local decision server (fallback: ``roleplay``)."""
        prompt = (
            "Classify the tabletop RPG player's message into one action intent.\n"
            f"Player: {player_input}"
        )
        result = await self.decision.decide(prompt, kind="choice", options=INTENT_OPTIONS)
        if isinstance(result, dict):
            choice = result.get("choice") or result.get("answer") or result.get("value")
            if isinstance(choice, str) and choice in INTENT_OPTIONS:
                return choice
        return "roleplay"

    async def assess_turn(self, player_input: str, *, genre: str = "fantasy") -> dict[str, Any]:
        """Run parallel local Decision gates (:8090) with zero extra cloud LLM tokens."""
        intent_task = self.classify_intent(player_input)
        roll_task = self.decision.decide(
            f"Does this tabletop RPG action have uncertain risk requiring a dice roll?\nPlayer: {player_input}",
            kind="noul",
        )
        diff_task = self.decision.decide(
            f"How difficult is this tabletop RPG action?\nPlayer: {player_input}",
            kind="choice",
            options=DIFFICULTY_OPTIONS,
        )
        mood_task = self.decision.decide(
            f"What emotional delivery tone best fits the response to this action?\nPlayer: {player_input}",
            kind="choice",
            options=MOOD_OPTIONS,
        )
        rules_fit_task = self.decision.decide(
            f"In a '{genre}' RPG, does strictly enforcing a mechanical rule/stat check fit this action "
            f"(answer no for pure emotion, narrative transitions, or out-of-genre rules)?\nPlayer: {player_input}",
            kind="noul",
        )
        shift_task = self.decision.decide(
            "Does this player action likely cause a meaningful story shift (new clue, betrayal, "
            "alliance, major risk, or change of plan) worth updating off-screen plot notes?\n"
            f"Player: {player_input}",
            kind="noul",
        )
        adv_task = self.decision.decide(
            "Does this player action clearly earn tactical advantage (ambush, flanking, clever prep) "
            "or disadvantage (blind, wounded, reckless, terrible footing)?\n"
            f"Player: {player_input}",
            kind="choice",
            options=["none", "advantage", "disadvantage"],
        )
        mode_task = self.decision.decide(
            "What response shape fits this tabletop RPG player turn best?\n"
            f"Player: {player_input}",
            kind="choice",
            options=REPLY_MODE_OPTIONS,
        )
        intent, roll_res, diff_res, mood_res, rules_fit_res, shift_res, adv_res, mode_res = await asyncio.gather(
            intent_task, roll_task, diff_task, mood_task, rules_fit_task, shift_task, adv_task, mode_task
        )

        needs_roll = False
        if isinstance(roll_res, dict):
            raw_yes = roll_res.get("answer")
            if isinstance(raw_yes, bool):
                needs_roll = raw_yes
            elif isinstance(raw_yes, str):
                needs_roll = raw_yes.strip().lower() in ("yes", "true", "1")
            elif isinstance(roll_res.get("score"), (int, float)):
                needs_roll = float(roll_res["score"]) >= 0.65

        # Default True when :8090 is offline so normal rules still apply
        rules_fit = True
        if isinstance(rules_fit_res, dict):
            rf_yes = rules_fit_res.get("answer")
            if isinstance(rf_yes, bool):
                rules_fit = rf_yes
            elif isinstance(rf_yes, str):
                rules_fit = rf_yes.strip().lower() not in ("no", "false", "0")
            elif isinstance(rules_fit_res.get("score"), (int, float)):
                rules_fit = float(rules_fit_res["score"]) >= 0.35

        story_shifted = False
        if isinstance(shift_res, dict):
            sh_yes = shift_res.get("answer")
            if isinstance(sh_yes, bool):
                story_shifted = sh_yes
            elif isinstance(sh_yes, str):
                story_shifted = sh_yes.strip().lower() in ("yes", "true", "1")
            elif isinstance(shift_res.get("score"), (int, float)):
                story_shifted = float(shift_res["score"]) >= 0.7

        difficulty = "medium"
        if isinstance(diff_res, dict):
            d_choice = diff_res.get("choice") or diff_res.get("answer") or diff_res.get("value")
            if isinstance(d_choice, str) and d_choice in DIFFICULTY_OPTIONS:
                difficulty = d_choice

        scene_mood = ""
        if isinstance(mood_res, dict):
            m_choice = mood_res.get("choice") or mood_res.get("answer") or mood_res.get("value")
            if isinstance(m_choice, str) and m_choice in MOOD_OPTIONS:
                scene_mood = m_choice

        auto_advantage: str | None = None
        if isinstance(adv_res, dict):
            a_choice = adv_res.get("choice") or adv_res.get("answer") or adv_res.get("value")
            if a_choice in ("advantage", "disadvantage"):
                auto_advantage = a_choice

        reply_mode = "calm_beat"
        if isinstance(mode_res, dict):
            rm_choice = mode_res.get("choice") or mode_res.get("answer") or mode_res.get("value")
            if isinstance(rm_choice, str) and rm_choice in REPLY_MODE_OPTIONS:
                reply_mode = rm_choice

        return {
            "intent": intent,
            "needs_roll": needs_roll,
            "rules_fit": rules_fit,
            "story_shifted": story_shifted,
            "advantage": auto_advantage,
            "reply_mode": reply_mode,
            "difficulty": difficulty,
            "scene_mood": scene_mood,
        }

    async def pick_npc_voice(self, *, player_input: str, location: str = "") -> str:
        """Pick a distinct NPC speaking vibe via local Decision (:8090)."""
        res = await self.decision.decide(
            f"Location: {location or 'scene'}\nPlayer: {player_input[:200]}\n"
            "What distinct voice/attitude fits the NPC speaking in this moment (avoid flat/generic)?",
            kind="choice",
            options=NPC_VOICE_OPTIONS,
        )
        if isinstance(res, dict):
            choice = res.get("choice") or res.get("answer") or res.get("value")
            if isinstance(choice, str) and choice in NPC_VOICE_OPTIONS:
                return choice
        return ""

    async def check_is_stalling(self, *, prev_dm_reply: str, latest_dm_reply: str) -> bool:
        """Detect if the latest DM reply is circling the same scene/tension without progress."""
        if not prev_dm_reply.strip() or not latest_dm_reply.strip():
            return False
        res = await self.decision.decide(
            f"Previous DM beat: {prev_dm_reply[:350]}\n\n"
            f"Latest DM beat: {latest_dm_reply[:350]}\n\n"
            "Is the latest beat repeating the same scene/tension without meaningfully advancing anything?",
            kind="noul",
        )
        if isinstance(res, dict):
            ans = res.get("answer")
            return (
                ans is True
                or (isinstance(ans, str) and ans.strip().lower() in ("yes", "true", "1"))
                or (isinstance(res.get("score"), (int, float)) and float(res["score"]) >= 0.72)
            )
        return False

    async def assess_damage_severity(
        self,
        *,
        player_input: str,
        intent: str,
        critical_failure: bool = False,
    ) -> str:
        """Scale failed-check damage to the fiction via local Decision (:8090)."""
        res = await self.decision.decide(
            f"Intent: {intent}. A risky RPG action failed.\n"
            f"Player: {player_input[:220]}\n"
            "How severe should physical harm or injury be?",
            kind="choice",
            options=["none", "minor", "serious", "lethal"],
        )
        if isinstance(res, dict):
            choice = res.get("choice") or res.get("answer") or res.get("value")
            if choice in ("none", "minor", "serious", "lethal"):
                return choice
        return "serious" if critical_failure else "minor"

    async def assess_npc_reaction(
        self,
        *,
        target_name: str,
        player_input: str,
        dm_reply: str,
    ) -> str:
        """Classify how a faction or NPC reacted via local Decision (:8090)."""
        res = await self.decision.decide(
            f"Target: {target_name}\n"
            f"Player: {player_input[:200]}\n"
            f"DM: {dm_reply[:300]}\n"
            f"How did {target_name}'s attitude/trust toward the player shift?",
            kind="choice",
            options=["warmer", "unchanged", "colder", "hostile"],
        )
        if isinstance(res, dict):
            choice = res.get("choice") or res.get("answer") or res.get("value")
            if choice in ("warmer", "unchanged", "colder", "hostile"):
                return choice
        return "unchanged"

    async def rerank_list(self, query: str, items: list[str], *, top_n: int = 4) -> list[str]:
        """Lightweight helper to prune any string list via ``:8804`` reranker."""
        clean = [s.strip() for s in items if s and s.strip()]
        if len(clean) <= top_n:
            return clean
        ranked = await self.rerank.rerank(query, clean, top_n=top_n)
        if not ranked:
            return clean[:top_n]
        return [clean[idx] for idx, _score in ranked if 0 <= idx < len(clean)]

    async def evaluate_clock_ticks(
        self,
        clocks: list[Any],
        *,
        player_input: str,
        dm_reply: str,
    ) -> list[str]:
        """Ask local Decision (:8090) in parallel which active clocks earned +1 tick."""
        active = [c for c in clocks if not getattr(c, "completed", False)]
        if not active:
            return []

        async def _check(clock: Any) -> str | None:
            prompt = (
                f"Clock: '{clock.label}' (kind: {clock.kind}, consequence: {clock.consequence or 'escalates'}).\n"
                "Did this tabletop RPG turn genuinely advance this clock by 1 step? "
                "Answer yes ONLY if time passed, noise/risk increased, or the threat progressed.\n"
                f"Player: {player_input[:200]}\nDM: {dm_reply[:350]}"
            )
            res = await self.decision.decide(prompt, kind="noul")
            if isinstance(res, dict):
                ans = res.get("answer")
                hit = (
                    ans is True
                    or (isinstance(ans, str) and ans.strip().lower() in ("yes", "true", "1"))
                    or (isinstance(res.get("score"), (int, float)) and float(res["score"]) >= 0.72)
                )
                if hit:
                    return str(clock.id)
            return None

        results = await asyncio.gather(*(_check(c) for c in active))
        return [cid for cid in results if cid][:2]

    async def check_earned_interrupt(
        self,
        *,
        player_input: str,
        planned_beats: list[str],
        secret_twists: list[str],
    ) -> bool:
        """Ask local Decision (:8090) if a quiet action springs a planned trap/twist."""
        hooks = [h.strip() for h in [*planned_beats[:4], *secret_twists[:3]] if h and h.strip()]
        if not hooks:
            return False
        prompt = (
            "Planned surprises / traps / twists waiting in the DM's notebook:\n- "
            + "\n- ".join(hooks)
            + f"\n\nPlayer action: {player_input[:240]}\n"
            "Does this action genuinely trigger one of those surprises, traps, or twists RIGHT NOW?"
        )
        res = await self.decision.decide(prompt, kind="noul")
        if isinstance(res, dict):
            ans = res.get("answer")
            return (
                ans is True
                or (isinstance(ans, str) and ans.strip().lower() in ("yes", "true", "1"))
                or (isinstance(res.get("score"), (int, float)) and float(res["score"]) >= 0.72)
            )
        return False

    async def detect_location_change(
        self,
        *,
        player_input: str,
        dm_reply: str,
        current_location: str,
        known_locations: list[str],
    ) -> str | None:
        """Detect movement between known locations using local Decision (:8090)."""
        candidates = [loc for loc in known_locations if loc and loc != current_location]
        if not candidates:
            return None
        moved_res = await self.decision.decide(
            f"Current location: '{current_location}'.\n"
            "Did the player physically arrive at a different named location in this turn?\n"
            f"Player: {player_input[:200]}\nDM: {dm_reply[:350]}",
            kind="noul",
        )
        moved = False
        if isinstance(moved_res, dict):
            ans = moved_res.get("answer")
            moved = (
                ans is True
                or (isinstance(ans, str) and ans.strip().lower() in ("yes", "true", "1"))
                or (isinstance(moved_res.get("score"), (int, float)) and float(moved_res["score"]) >= 0.72)
            )
        if not moved:
            return None
        options = [*candidates, "stay_here"]
        pick_res = await self.decision.decide(
            f"Which known location did the player arrive at?\n"
            f"Player: {player_input[:200]}\nDM: {dm_reply[:350]}",
            kind="choice",
            options=options,
        )
        if isinstance(pick_res, dict):
            choice = pick_res.get("choice") or pick_res.get("answer") or pick_res.get("value")
            if isinstance(choice, str) and choice in candidates:
                return choice
        return None

    async def rerank_context(self, query: str, snippets: list[str], *, top_n: int = 6) -> list[str]:
        """Keep the most relevant memory/lore snippets via ``bge-reranker-v2-m3``."""
        clean = [s.strip() for s in snippets if s and s.strip()]
        if len(clean) <= top_n:
            return clean
        ranked = await self.rerank.rerank(query, clean, top_n=top_n)
        if not ranked:
            return clean[:top_n]
        return [clean[idx] for idx, _score in ranked if 0 <= idx < len(clean)]

    def build_system_prompt(self, ruleset: RuleSet) -> str:
        return (
            "You are the Game Master for a tabletop RPG. Stay in character, keep it natural, "
            "and let the player's choices and the game state drive what happens.\n"
            "Keep each beat concise: usually 2–4 short sentences (about 35–65 words), with brief paragraphs. "
            "Answer simple dialogue or questions in 1–2 sentences. Lead with the concrete outcome, preserve meaningful details, "
            "avoid recapping the scene or repeating choices, and stop at a natural moment for the player to act.\n\n"
            "You may optionally start with a single `[cue: tense|warm|eerie|urgent|hushed|combat]` tag for voice.\n\n"
            + format_rules_for_prompt(ruleset)
        )

    def build_user_prompt(
        self,
        *,
        state_snapshot: str,
        recalled_snippets: list[str],
        history_text: str,
        player_input: str,
        intent: str,
        roll_outcome: RollOutcome | None = None,
    ) -> str:
        parts: list[str] = [f"### LIVE CAMPAIGN STATE\n{state_snapshot}"]
        if recalled_snippets:
            parts.append("### RELEVANT MEMORY & LORE\n" + "\n".join(f"- {s}" for s in recalled_snippets))
        if history_text.strip():
            parts.append(f"### RECENT EXCHANGES\n{history_text.strip()}")
        parts.append(f"### PLAYER INTENT (hint): {intent}")
        if roll_outcome is not None:
            parts.append(
                f"### SERVER-ROLLED OUTCOME (BINDING — honor this result exactly)\n{roll_outcome.summary}"
            )
        parts.append(f"### PLAYER ACTION\n{player_input}")
        parts.append("Narrate what happens next. Acknowledge any recent roll, loot, rest, or state change.")
        return "\n\n".join(parts)

    async def assemble_user_prompt(
        self,
        *,
        state_snapshot: str,
        recalled_snippets: list[str],
        history_text: str,
        player_input: str,
        intent: str,
        roll_outcome: RollOutcome | None = None,
        director_notes: str = "",
    ) -> str:
        """Assemble the DM user prompt via MAR's ``ContextPipeline``."""
        req = RunRequest(
            run_id=f"dm-{uuid.uuid4().hex[:12]}",
            agent_id="dnd-dm",
            input=player_input,
            metadata={
                "state_snapshot": state_snapshot,
                "director_notes": director_notes,
                "recalled_snippets": recalled_snippets,
                "history_text": history_text,
                "intent": intent,
                "roll_summary": roll_outcome.summary if roll_outcome is not None else "",
            },
        )
        run_ctx = RunContext.from_request(req)
        fragments = await self.context_pipeline.assemble(DM_PROVIDER_ORDER, context=run_ctx)
        return "\n\n".join(str(f.content) for f in fragments if f.content)

    async def stream_turn(
        self,
        *,
        ruleset: RuleSet,
        state_snapshot: str,
        recalled_snippets: list[str],
        history_text: str,
        player_input: str,
        intent: str,
        roll_outcome: RollOutcome | None = None,
        director_notes: str = "",
    ) -> AsyncIterator[str]:
        system_prompt = self.build_system_prompt(ruleset)
        user_prompt = await self.assemble_user_prompt(
            state_snapshot=state_snapshot,
            recalled_snippets=recalled_snippets,
            history_text=history_text,
            player_input=player_input,
            intent=intent,
            roll_outcome=roll_outcome,
            director_notes=director_notes,
        )
        import os

        story_max_tokens = int(os.getenv("DND_STORY_MAX_TOKENS", "200") or 200)
        async for token in self.llm.generate_text_stream(
            user_prompt,
            task_type="story",
            system_prompt=system_prompt,
            model_override=ruleset.voice.dm_voice_model.strip() or None,
            max_tokens=story_max_tokens,
        ):
            yield token

    async def suggest_actions(self, dm_reply: str, ruleset: RuleSet) -> list[str]:
        """Generate 3–4 short, tappable mobile action chips from the latest DM beat."""
        prompt = (
            "Given this Game Master narration, return ONLY a JSON array of 4 short, punchy, "
            "first-person player action options (3 to 7 words each). No markdown, no explanation.\n\n"
            f"Genre: {ruleset.genre}\n"
            f"Narration:\n{dm_reply[-1200:]}"
        )
        try:
            raw = await self.llm.generate_text(
                prompt,
                task_type="logic",
                system_prompt="Return ONLY a valid JSON array of 4 short strings.",
            )
            items = _parse_json_list(raw)
            return items[:4]
        except Exception:
            return []

    async def propose_rule_patch(self, request_text: str, ruleset: RuleSet) -> dict[str, Any]:
        """Translate a natural-language house-rule tweak into a validated partial RuleSet patch."""
        prompt = (
            "Translate the player's request into a minimal JSON patch for the active RuleSet.\n"
            "Allowed keys: core_roll (d20|2d6|d100|diceless), combat_style (tactical|theater|clock), "
            "failure_mode (fail_forward|strict|story_first), stakes (death_saves|scars|capture|plot_armor), "
            "difficulty_bands, add_house_rules (list of strings), remove_house_rules (list of strings), "
            "voice ({prose_style, pacing, content_boundaries}).\n"
            "Return ONLY a JSON object.\n\n"
            f"Current RuleSet:\n{ruleset.model_dump_json()}\n\n"
            f"Request: {request_text}"
        )
        raw = await self.llm.generate_text(
            prompt,
            task_type="logic",
            system_prompt="Return ONLY a valid JSON object representing the patch.",
        )
        return _parse_json_object(raw)

    async def generate_recap(self, history_text: str, ruleset: RuleSet, character_name: str = "") -> str:
        """Create a crisp 3-sentence 'Previously On...' recap ready for text or audio playback."""
        prompt = (
            f"Write a punchy, atmospheric 3-sentence 'Previously on...' recap for {character_name or 'the hero'} "
            f"in the style of {ruleset.voice.prose_style}. End with the current danger or open hook.\n\n"
            f"Recent events:\n{history_text[-2500:]}"
        )
        return await self.llm.generate_text(
            prompt,
            task_type="story",
            system_prompt="You are a concise tabletop Game Master giving a dramatic session recap.",
            model_override=ruleset.voice.dm_voice_model.strip() or None,
        )

    async def pitch_session_zero(
        self,
        *,
        world_idea: str,
        style: str,
        ruleset: RuleSet,
    ) -> dict[str, Any]:
        """Pitch 3 campaign hooks + 1 suggested opening beat tailored to any world & play style."""
        prompt = (
            "You are kicking off Session Zero for a 1–3 player tabletop campaign.\n"
            f"World / vibe: {world_idea}\n"
            f"Play style: {style}\n"
            f"RuleSet: {ruleset.name} ({ruleset.core_roll}, {ruleset.stakes})\n\n"
            "Return ONLY valid JSON with:\n"
            '{"title": "...", "tone_summary": "...", "suggested_voice_model": "", '
            '"hooks": [{"name": "...", "pitch": "...", "starting_scene": "..."}], '
            '"perk_ideas": [{"name": "...", "pro": "...", "con": "..."}]}\n'
            "Provide exactly 3 hooks and 3 perk_ideas."
        )
        raw = await self.llm.generate_text(
            prompt,
            task_type="story",
            system_prompt="Return ONLY valid JSON.",
            model_override=ruleset.voice.dm_voice_model.strip() or None,
        )
        return _parse_json_object(raw)
