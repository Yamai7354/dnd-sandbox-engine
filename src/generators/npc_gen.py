"""
GEN-3: NPC & Monster Generator
Procedurally creates NPCs and hostile creatures with world-aware context.
"""
import json
from typing import Optional, List
from .base import BaseGenerator
from core.world_state.schema import create_entity_id, EntityType


class NPCGenerator(BaseGenerator):
    """
    Context-aware NPC generation. Reads settlement/faction context to produce
    NPCs with appropriate dispositions, dialogue styles, and quest hooks.
    """

    async def generate_npc(self, location: str, occupation: str = "Commoner",
                           faction_id: Optional[str] = None,
                           settlement_context: str = "",
                           tension_level: int = 50) -> Optional[dict]:
        disposition_hint = "Neutral"
        if tension_level > 70:
            disposition_hint = "Fearful or Hostile"
        elif tension_level < 30:
            disposition_hint = "Friendly"

        prompt = f"""
        Generate a D&D NPC with the following context:
        Location: {location}
        Occupation: {occupation}
        Regional Tension: {tension_level}/100
        Settlement Context: {settlement_context}
        Likely Disposition: {disposition_hint}

        Return strictly formatted JSON:
        - "name": Culturally appropriate name
        - "race": Fantasy race
        - "class": Optional combat class or null
        - "occupation": Their role
        - "disposition": "Friendly", "Neutral", "Hostile", or "Fearful"
        - "dialogue_style": Brief description of how they speak (e.g., "gruff and suspicious", "warm and motherly")
        - "quest_hooks": list of 0-2 potential quest hooks they could offer
        - "description": 1-2 sentences physical description
        """

        system_prompt = "You are a D&D NPC Creator. Return strictly formatted JSON only."

        try:
            res = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
            clean = res.strip().replace("```json", "").replace("```", "")
            data = json.loads(clean)

            npc_id = create_entity_id(EntityType.NPC)

            npc = {
                "id": npc_id,
                "entity_type": EntityType.NPC.value,
                "name": data.get("name", f"NPC_{occupation}"),
                "race": data.get("race", "Human"),
                "character_class": data.get("class"),
                "occupation": occupation,
                "disposition": data.get("disposition", "Neutral"),
                "dialogue_style": data.get("dialogue_style", ""),
                "quest_hooks": data.get("quest_hooks", []),
                "description": data.get("description", ""),
                "faction_id": faction_id,
                "settlement_id": location,
            }

            safe_name = npc["name"].replace(" ", "_").replace("'", "")
            md = f"""---
type: NPC
race: {npc['race']}
occupation: {npc['occupation']}
location: {location}
disposition: {npc['disposition']}
---

# {npc['name']}

{npc['description']}

**Dialogue Style:** {npc['dialogue_style']}

**Quest Hooks:**
{"".join([f'- {h}' + chr(10) for h in npc['quest_hooks']]) if npc['quest_hooks'] else '- None currently'}
"""
            self.save_to_vault(f"Characters/NPC/{safe_name}.md", md)

            # --- Phase 7: Graph Persistence ---
            if self.state_manager:
                await self.state_manager.apply_patch(
                    entity_id=npc_id,
                    patch_data=npc,
                    parent_id=location,
                    source="generator",
                    event_type="create",
                    description=f"NPC {npc['name']} generated."
                )

            # NM-1: Create per-NPC MGL namespace (fire-and-forget)
            mgl_url = __import__("os").getenv("MGL_URL", "http://127.0.0.1:8080")
            import asyncio
            from core.npc_memory import create_npc_namespace
            asyncio.create_task(create_npc_namespace(npc_id, mgl_url))

            return npc

        except Exception as e:
            print(f"NPCGenerator error: {e}")
            return None


class MonsterGenerator(BaseGenerator):
    """
    Generates hostile creatures scaled to player level and regional tension.
    Produces loot tables that can chain into the ItemGenerator.
    """

    async def generate_monster(self, region: str, difficulty_tier: str = "Medium",
                                encounter_type: str = "wild_creature",
                                player_level: int = 1) -> Optional[dict]:
        prompt = f"""
        Generate a D&D monster/creature for a combat encounter:
        Region: {region}
        Difficulty: {difficulty_tier}
        Encounter Type: {encounter_type}
        Player Level: {player_level}

        Return strictly formatted JSON:
        - "name": Creature name
        - "monster_type": "Beast", "Undead", "Fiend", "Aberration", "Humanoid", "Dragon", "Construct"
        - "challenge_rating": "{difficulty_tier}" (match the input difficulty)
        - "abilities": list of 2-3 combat abilities (name + brief effect)
        - "behavior_pattern": "aggressive", "defensive", "ambush", or "territorial"
        - "loot_description": What the creature drops when defeated (1-2 items)
        - "description": 1-2 sentences visual description
        """

        system_prompt = "You are a D&D Monster Manual author. Return strictly formatted JSON only."

        try:
            res = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
            clean = res.strip().replace("```json", "").replace("```", "")
            data = json.loads(clean)

            mon_id = create_entity_id(EntityType.MONSTER)

            monster_type = data.get("monster_type", "Beast")

            # Assign faction_id for humanoid enemies so rep consequences fire on kill
            faction_id = ""
            if monster_type == "Humanoid" and self.state_manager:
                try:
                    rows = self.state_manager._run_cypher(
                        "MATCH (f {entity_type: 'faction'}) RETURN f.id AS id LIMIT 1"
                    )
                    if rows:
                        faction_id = rows[0].get("id", "")
                except Exception:
                    pass

            monster = {
                "id": mon_id,
                "entity_type": EntityType.MONSTER.value,
                "name": data.get("name", "Unknown Creature"),
                "monster_type": monster_type,
                "challenge_rating": data.get("challenge_rating", difficulty_tier),
                "abilities": data.get("abilities", []),
                "behavior_pattern": data.get("behavior_pattern", "aggressive"),
                "loot_description": data.get("loot_description", "Nothing of value"),
                "description": data.get("description", ""),
                "faction_id": faction_id,
            }

            # --- Phase 7: Graph Persistence ---
            if self.state_manager:
                await self.state_manager.apply_patch(
                    entity_id=mon_id,
                    patch_data=monster,
                    parent_id=region, # Link to region
                    source="generator",
                    event_type="create",
                    description=f"Monster {monster['name']} spawned in {region}."
                )

            return monster

        except Exception as e:
            print(f"MonsterGenerator error: {e}")
            return None
