"""
GEN-1: Character Generator
Procedurally creates player characters and major NPCs with full stat blocks,
backstories, and graph relationships.
"""
import json
from typing import Optional
from .base import BaseGenerator
from core.world_state.schema import create_entity_id, EntityType


class CharacterGenerator(BaseGenerator):
    """
    Generates fully realized characters with semantic stat tags,
    personality traits, and world-anchored backstories.
    """

    async def generate_character(self, race: str = "Human", character_class: str = "Fighter",
                                  level: int = 1, origin_context: str = "",
                                  faction_id: Optional[str] = None,
                                  settlement_id: Optional[str] = None) -> Optional[dict]:
        prompt = f"""
        Generate a unique D&D character with the following parameters:
        Race: {race}
        Class: {character_class}
        Level: {level}
        Origin Context: {origin_context}

        Return a strictly formatted JSON object with these fields:
        - "name": A culturally appropriate name for the race
        - "alignment": e.g., "Chaotic Good", "Lawful Evil"
        - "backstory": 2-3 sentences explaining their origin and motivation
        - "traits": list of 2 personality traits
        - "bonds": list of 1-2 bonds (what they care about)
        - "flaws": list of 1 flaw
        - "stats": object with keys "strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"
            Each stat should be a semantic tag: "Very Low", "Low", "Average", "High", "Very High", "Exceptional"
        - "hp": semantic tag for health pool ("Low", "Average", "High", "Very High")
        - "ac": semantic tag for armor class ("Low Defense", "Moderate Defense", "High Defense")

        Make the character feel believable and grounded in the world context.
        """

        system_prompt = "You are a D&D Character Creator. Return strictly formatted JSON only."

        try:
            res = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
            clean = res.strip().replace("```json", "").replace("```", "")
            data = json.loads(clean)

            char_id = create_entity_id(EntityType.CHARACTER)

            character = {
                "id": char_id,
                "entity_type": EntityType.CHARACTER.value,
                "name": data.get("name", f"Unnamed {race} {character_class}"),
                "race": race,
                "character_class": character_class,
                "level": level,
                "alignment": data.get("alignment", "True Neutral"),
                "backstory": data.get("backstory", ""),
                "traits": data.get("traits", []),
                "bonds": data.get("bonds", []),
                "flaws": data.get("flaws", []),
                "stats": data.get("stats", {}),
                "hp": data.get("hp", "Average"),
                "ac": data.get("ac", "Low Defense"),
                "faction_id": faction_id,
                "settlement_id": settlement_id,
                "description": data.get("backstory", ""),
            }

            # Save to Obsidian vault
            safe_name = character["name"].replace(" ", "_").replace("'", "")
            md_content = self._to_markdown(character)
            self.save_to_vault(f"Characters/{safe_name}.md", md_content)

            # --- Phase 7: Graph Persistence ---
            if self.state_manager:
                await self.state_manager.apply_patch(
                    entity_id=char_id,
                    patch_data=character,
                    parent_id=settlement_id, # Links to settlement via CONTAINS
                    source="generator",
                    event_type="create",
                    description=f"Character {character['name']} generated."
                )

            return character

        except Exception as e:
            print(f"CharacterGenerator error: {e}")
            return None

    def _to_markdown(self, char: dict) -> str:
        stats = char.get("stats", {})
        stat_block = "\n".join([f"| {k.title()} | {v} |" for k, v in stats.items()])

        return f"""---
type: Character
race: {char['race']}
class: {char['character_class']}
level: {char['level']}
alignment: {char['alignment']}
---

# {char['name']}

**Race:** {char['race']} | **Class:** {char['character_class']} | **Level:** {char['level']}
**Alignment:** {char['alignment']} | **HP:** {char['hp']} | **AC:** {char['ac']}

## Stats
| Stat | Value |
|---|---|
{stat_block}

## Backstory
{char.get('backstory', '')}

## Personality
**Traits:** {', '.join(char.get('traits', []))}
**Bonds:** {', '.join(char.get('bonds', []))}
**Flaws:** {', '.join(char.get('flaws', []))}
"""
