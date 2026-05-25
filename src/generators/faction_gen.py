"""
GEN-4: Guild & Faction Generator
Procedurally creates guilds/factions that integrate into the existing faction simulation.
"""
import json
from typing import Optional, List
from .base import BaseGenerator
from core.world_state.schema import create_entity_id, EntityType


class FactionGenerator(BaseGenerator):
    """
    Creates new factions/guilds that immediately integrate into the world simulation.
    Generates leadership NPCs, political stances, and relationship edges.
    """

    def __init__(self, vault, router, state_manager=None, faction_manager=None):
        super().__init__(vault, router, state_manager)
        self.faction_manager = faction_manager

    GUILD_TYPES = ["merchant", "military", "arcane", "religious", "thieves"]

    async def generate_faction(self, region: str, guild_type: str = "merchant",
                                ideological_seed: str = "",
                                existing_factions: List[str] = None) -> Optional[dict]:
        existing_str = ", ".join(existing_factions or [])

        prompt = f"""
        Generate a D&D guild/faction for the following context:
        Region: {region}
        Guild Type: {guild_type}
        Ideological Seed: {ideological_seed}
        Existing Factions in Region: {existing_str or "None known"}

        Return strictly formatted JSON:
        - "name": Faction name (evocative and memorable)
        - "guild_type": "{guild_type}"
        - "description": 2-3 sentences describing the faction
        - "primary_goal": Their main objective
        - "secondary_goal": A secondary aim
        - "leader_name": Name of the faction leader
        - "leader_race": Race of the leader
        - "leader_occupation": Their role title
        - "headquarters_description": Where they operate from
        - "membership_requirements": What it takes to join
        - "preferred_tactics": list of 2-3 tactical approaches
        - "relationships": list of objects with "faction_name" and "stance" ("allied", "neutral", "hostile")
          representing their stance toward existing factions
        - "aggression_level": integer 0-100
        - "influence": integer 0-100
        """

        system_prompt = "You are a D&D political worldbuilder. Return strictly formatted JSON only."

        try:
            res = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
            clean = res.strip().replace("```json", "").replace("```", "")
            data = json.loads(clean)

            faction_id = create_entity_id(EntityType.FACTION)

            faction = {
                "id": faction_id,
                "entity_type": EntityType.FACTION.value,
                "name": data.get("name", f"The {guild_type.title()} Guild"),
                "guild_type": guild_type,
                "description": data.get("description", ""),
                "primary_goal": data.get("primary_goal", ""),
                "secondary_goal": data.get("secondary_goal", ""),
                "leader_name": data.get("leader_name", "Unknown"),
                "leader_race": data.get("leader_race", "Human"),
                "leader_occupation": data.get("leader_occupation", "Guild Master"),
                "headquarters_description": data.get("headquarters_description", ""),
                "membership_requirements": data.get("membership_requirements", ""),
                "preferred_tactics": data.get("preferred_tactics", []),
                "relationships": data.get("relationships", []),
                "aggression_level": data.get("aggression_level", 50),
                "influence": data.get("influence", 50),
                "reputation_with_player": 50,
            }

            # Save to vault
            safe_name = faction["name"].replace(" ", "_").replace("'", "")
            md = f"""---
type: Faction
guild_type: {faction['guild_type']}
influence: {faction['influence']}
aggression: {faction['aggression_level']}
---

# {faction['name']}

{faction['description']}

## Leadership
**Leader:** {faction['leader_name']} ({faction['leader_race']}, {faction['leader_occupation']})

## Goals
- **Primary:** {faction['primary_goal']}
- **Secondary:** {faction['secondary_goal']}

## Membership
{faction['membership_requirements']}

## Tactics
{chr(10).join(['- ' + t for t in faction['preferred_tactics']])}

## Relationships
{chr(10).join(['- ' + r.get('faction_name', '?') + ': ' + r.get('stance', 'neutral') for r in faction['relationships']])}
"""
            self.save_to_vault(f"Factions/{safe_name}.md", md)

            # --- Phase 7: Graph Persistence ---
            if self.state_manager:
                await self.state_manager.apply_patch(
                    entity_id=faction_id,
                    patch_data=faction,
                    source="generator",
                    event_type="create",
                    description=f"Faction '{faction['name']}' established in {region}."
                )
                
                # Establish Relationships (GEN-4.2) — resolve name to ID and create Neo4j edges
                for rel in faction.get("relationships", []):
                    target_name = rel.get("faction_name", "")
                    stance = rel.get("stance", "neutral")
                    edge_type = {"allied": "ALLIED_TO", "hostile": "HOSTILE_TOWARDS"}.get(stance, "NEUTRAL_TOWARDS")
                    rows = self.state_manager._run_cypher(
                        "MATCH (n) WHERE n.entity_type = 'faction' AND n.name CONTAINS $name RETURN n.id AS id LIMIT 1",
                        name=target_name,
                    )
                    if rows and rows[0].get("id"):
                        self.state_manager.create_relationship(faction_id, rows[0]["id"], edge_type)
                        print(f"Edge created: {faction['name']} -[{edge_type}]-> {target_name}")

            return faction

        except Exception as e:
            print(f"FactionGenerator error: {e}")
            return None
