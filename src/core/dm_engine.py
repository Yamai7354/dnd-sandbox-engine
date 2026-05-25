import asyncio
import json
import os
import httpx
from typing import List, Dict, Any, Optional
from .llm_client import ModelRouter
from .dm_prompts import DM_CORE_PROMPT, DM_PERSONALITY, DM_SYSTEM_HEADER, INTENT_REASONING_PROMPT, GENRE_CONTEXTS

async def generate_character(vault, router, race="Human", char_class="Fighter", level=1, origin=""):
    """
    GEN-1.4: Hook to CharacterGenerator.
    """
    from generators.character_gen import CharacterGenerator
    gen = CharacterGenerator(vault, router)
    return await gen.generate_character(race=race, character_class=char_class, level=level, origin_context=origin)

async def generate_npc(vault, router, location, occupation="Commoner", tension=50):
    """
    GEN-3.2: Hook to NPCGenerator.
    """
    from generators.npc_gen import NPCGenerator
    gen = NPCGenerator(vault, router)
    return await gen.generate_npc(location=location, occupation=occupation, tension_level=tension)

async def generate_equipment(category: str, origin_context: str, owner_id: Optional[str] = None, state_manager=None):
    """
    IG-70: DM Agent Interface to procedurally forge items.
    """
    from ..generators.item_gen import ItemGenerator
    if not state_manager:
        return None
    generator = ItemGenerator(state_manager)
    return await generator.generate_item(category, origin_context, owner_id)

class DungeonMaster:
    """
    The Decision Pipeline for the D&D Assistant.
    Separates context injection, memory hooks, rules/personality, and AI generation.
    """
    def __init__(self, vault, llm_router: ModelRouter, neo_driver=None, mgl_url: str = None):
        self.vault = vault
        self.llm = llm_router
        self.neo_driver = neo_driver
        self.mgl_url = mgl_url or os.getenv("MGL_URL", "http://127.0.0.1:8080")

    async def get_memory_context(self, player_input: str) -> str:
        """
        Retrieves relevant episodic memory from MGL via semantic search.
        Falls back to a direct Neo4j graph scan if MGL is unavailable.
        """
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{self.mgl_url}/retrieve",
                    params={
                        "namespace": "dnd_world_state",
                        "query_text": player_input,
                        "limit": 5,
                    },
                    timeout=5,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    results = data.get("results", [])
                    if results:
                        lines = [f"- {r['memory_text']}" for r in results]
                        return "Relevant Memory:\n" + "\n".join(lines)
        except Exception as e:
            print(f"MGL memory retrieval failed: {e}")

        # Neo4j fallback — scan world entity graph for keyword matches
        if not self.neo_driver:
            return "No significant past events."
        query = """
        MATCH (n)-[r]->(m)
        WHERE toLower(n.name) CONTAINS toLower($input) OR toLower(m.name) CONTAINS toLower($input)
        RETURN n.name AS Source, type(r) AS Relationship, m.name AS Target
        LIMIT 5
        """
        try:
            first_word = player_input.split(" ")[0] if player_input else ""
            with self.neo_driver.session() as session:
                result = session.run(query, input=first_word)
                records = [f"- {record['Source']} {record['Relationship']} {record['Target']}" for record in result]
                if records:
                    return "Relevant Graph Memory:\n" + "\n".join(records)
        except Exception as e:
            print(f"Neo4j fallback failed: {e}")
        return "No significant past events."

    def build_context(self, world_context: str, memory_context: str, history: str, player_input: str,
                      reasoning: Optional[Dict] = None, arc_context: str = "",
                      character: Optional[Dict] = None, npc_context: str = "",
                      reputation_context: str = "", weapon_name: Optional[str] = None,
                      genre: str = "", session_notes: str = "",
                      foreshadowing_seeds: Optional[List] = None,
                      world_intrusion: str = "") -> str:
        """Constructs the grounding context block for the LLM."""
        reasoning_text = ""
        if reasoning:
            tone = reasoning.get("tone_guidance", "ominous")
            reasoning_text = (
                f"\nDM GUIDANCE — use this to shape your response, never output it:\n"
                f"Player intent: {reasoning.get('player_intent')}\n"
                f"World reaction: {reasoning.get('world_reaction')}\n"
                f"Consequences: {reasoning.get('consequences')}\n"
                f"Tone for this response: {tone}\n"
            )

        genre_section = GENRE_CONTEXTS.get(genre, "")
        arc_section = f"\nACTIVE STORY ARCS:\n{arc_context}\n" if arc_context else ""

        notes_section = (
            f"\nYOUR SESSION NOTES (written by you — read before you speak):\n{session_notes}\n"
            if session_notes else ""
        )

        seeds_section = ""
        if foreshadowing_seeds:
            active = [s for s in foreshadowing_seeds if not s.get("resolved")][:6]
            if active:
                seeds_list = "\n".join(f"- {s['description']}" for s in active)
                seeds_section = (
                    f"\nFORESHADOWING YOU'VE PLANTED (unresolved — find natural moments to call these back):\n"
                    f"{seeds_list}\n"
                )

        intrusion_section = (
            f"\nAMBIENT WORLD EVENT (weave this in naturally — don't announce it, just let it exist):\n{world_intrusion}\n"
            if world_intrusion else ""
        )

        char_section = ""
        if character:
            hp = character.get("hp", "?")
            max_hp = character.get("max_hp", "?")
            try:
                hp_status = (
                    "healthy" if int(hp) == int(max_hp)
                    else "bloodied" if int(hp) < int(max_hp) / 2
                    else "lightly wounded"
                )
            except (TypeError, ValueError):
                hp_status = "unknown condition"
            weapon_line = f"Weapon in hand: {weapon_name}" if weapon_name else "Weapon in hand: none"
            char_section = (
                f"\nPLAYER CHARACTER:\n"
                f"Name: {character.get('name', 'Unknown')} | "
                f"Race: {character.get('race', '?')} | "
                f"Class: {character.get('character_class', '?')} Lv{character.get('level', 1)} | "
                f"Alignment: {character.get('alignment', '?')}\n"
                f"Condition: {hp}/{max_hp} HP ({hp_status}) | AC {character.get('ac', 10)} | {weapon_line}\n"
                f"Backstory: {character.get('backstory', '')[:200]}\n"
                f"Ally: {character.get('ally', 'none')} | Rival: {character.get('rival', 'none')}\n"
            )

        npc_section = f"\nNPC HISTORY:\n{npc_context}\n" if npc_context else ""
        rep_section = f"\n{reputation_context}\n" if reputation_context else ""

        return f"""\
{genre_section}
WORLD CONTEXT:
{world_context}
{arc_section}{char_section}{rep_section}
MEMORY:
{memory_context}
{npc_section}{notes_section}{seeds_section}{intrusion_section}{reasoning_text}
RECENT CONVERSATION (last 10 exchanges):
{history}

PLAYER ACTION:
{player_input}

Write the Dungeon Master's response. Prose only. No mechanics. No meta-commentary. Move the world forward.
"""

    async def evaluate_intent(self, world_context: str, player_input: str) -> Optional[Dict[str, str]]:
        """
        Hidden Reasoning Layer (Optional/Swappable).
        Uses fast parsing LLM to decide on actions mechanically before letting
        the storyteller narrate it. Improves coherence.
        """
        prompt = f"World:\n{world_context}\n\nPlayer Input:\n{player_input}\n\n{INTENT_REASONING_PROMPT}"
        try:
            # Use the Macbook for fast logic evaluation
            response_text = await self.llm.generate_text(prompt, task_type="intent", system_prompt="You are a mechanical D&D rules adjudicator.")
            clean_json = response_text.strip().replace("```json", "").replace("```", "")
            return json.loads(clean_json)
        except Exception as e:
            print(f"Hidden Reasoning Failed: {e}")
            return None

    async def _check_theme_alignment(self, response: str, arc_context: str) -> None:
        """
        SG-10: Theme Enforcement System.
        Runs a fast Mistral check to flag if the DM response drifts from active arc themes.
        Non-blocking — logs the result but never suppresses the response.
        """
        if not arc_context or "No active story arcs" in arc_context:
            return

        prompt = f"""
Active Story Arc Context:
{arc_context}

DM Response to Check:
{response[:500]}

Does this DM response align with the active story arc's theme and tone?
Reply ONLY with valid JSON: {{"aligned": true/false, "reason": "one sentence"}}
"""
        try:
            raw = await self.llm.generate_text(
                prompt,
                task_type="memory",
                system_prompt="You are a narrative consistency checker. Return JSON only."
            )
            clean = raw.strip().replace("```json", "").replace("```", "")
            result = json.loads(clean)
            if not result.get("aligned", True):
                print(f"[SG-10 Theme Drift Detected] {result.get('reason', '')}")
        except Exception:
            pass  # Non-blocking — enforcement check failures are silent

    def _build_synthesis_prompt(self, world_context: str, memory_context: str, history_string: str,
                                  player_input: str, reasoning_dict: Optional[Dict], arc_context: str,
                                  character: Optional[Dict], npc_context: str, reputation_context: str,
                                  weapon_name: Optional[str], genre: str = "",
                                  session_notes: str = "", foreshadowing_seeds: Optional[List] = None,
                                  world_intrusion: str = "") -> str:
        context_block = self.build_context(
            world_context, memory_context, history_string, player_input,
            reasoning_dict, arc_context, character, npc_context, reputation_context, weapon_name, genre,
            session_notes, foreshadowing_seeds, world_intrusion,
        )
        return f"{DM_CORE_PROMPT}\n\n{DM_PERSONALITY}\n\n{context_block}"

    async def generate_dm_response(
        self,
        player_input: str,
        location_focus: str,
        history_records: List[Any],
        use_reasoning: bool = True,
        arc_context: str = "",
        character: Optional[Dict] = None,
        npc_context: str = "",
        reputation_context: str = "",
        weapon_name: Optional[str] = None,
        genre: str = "",
        session_notes: str = "",
        foreshadowing_seeds: Optional[List] = None,
        world_intrusion: str = "",
    ) -> str:
        """Non-streaming pipeline — returns full response string."""
        world_context = self.vault.load_world_context(location_focus)
        memory_context = await self.get_memory_context(player_input)
        history_string = "\n".join(
            [f"{msg.role.capitalize()}: {msg.content}" for msg in history_records[-10:]]
        )

        reasoning_dict = None
        if use_reasoning:
            reasoning_dict = await self.evaluate_intent(world_context, player_input)

        synthesis_prompt = self._build_synthesis_prompt(
            world_context, memory_context, history_string, player_input,
            reasoning_dict, arc_context, character, npc_context, reputation_context, weapon_name, genre,
            session_notes, foreshadowing_seeds, world_intrusion,
        )

        response = await self.llm.generate_text(
            synthesis_prompt, task_type="story", system_prompt=DM_SYSTEM_HEADER
        )

        if arc_context:
            asyncio.create_task(self._check_theme_alignment(response, arc_context))

        return response

    async def generate_dm_response_stream(
        self,
        player_input: str,
        location_focus: str,
        history_records: List[Any],
        use_reasoning: bool = True,
        arc_context: str = "",
        character: Optional[Dict] = None,
        npc_context: str = "",
        reputation_context: str = "",
        weapon_name: Optional[str] = None,
        genre: str = "",
        session_notes: str = "",
        foreshadowing_seeds: Optional[List] = None,
        world_intrusion: str = "",
    ):
        """Streaming pipeline — yields text tokens as they arrive from the LLM."""
        world_context = self.vault.load_world_context(location_focus)
        memory_context = await self.get_memory_context(player_input)
        history_string = "\n".join(
            [f"{msg.role.capitalize()}: {msg.content}" for msg in history_records[-10:]]
        )

        reasoning_dict = None
        if use_reasoning:
            reasoning_dict = await self.evaluate_intent(world_context, player_input)

        synthesis_prompt = self._build_synthesis_prompt(
            world_context, memory_context, history_string, player_input,
            reasoning_dict, arc_context, character, npc_context, reputation_context, weapon_name, genre,
            session_notes, foreshadowing_seeds, world_intrusion,
        )

        async for token in self.llm.generate_text_stream(
            synthesis_prompt, task_type="story", system_prompt=DM_SYSTEM_HEADER
        ):
            yield token
