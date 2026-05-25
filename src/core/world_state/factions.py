import json
from typing import Dict, Any, List
from .query import WorldQueryAPI
from .manager import WorldStateManager
from ..llm_client import ModelRouter

class FactionManager:
    """
    Handles Epic CO-2: Faction Simulation Engine
    Matches factions together, evaluates goals, and handles behavior logic.
    """
    def __init__(self, query_api: WorldQueryAPI, state_manager: WorldStateManager):
        self.query_api = query_api
        self.state_manager = state_manager
        self.llm = ModelRouter()

    async def build_relationship(self, source_faction_id: str, target_faction_id: str, relationship_type: str):
        """
        CO-12: Directly establishes a typed relationship edge in Neo4j.
        relationship_type: e.g. "ALLIED_TO", "HOSTILE_TOWARDS"
        """
        self.state_manager.create_relationship(source_faction_id, target_faction_id, relationship_type)

    async def generate_faction_goals(self, faction_id: str) -> bool:
        """
        CO-10: Faction Goals Generator
        Uses Mistral to assign primary/secondary goals based on faction identity.
        """
        faction = await self.query_api.get_entity_by_id(faction_id)
        if not faction:
            return False
            
        fac_data = faction.get("properties", {})
        prompt = f"""
        Given the faction '{fac_data.get('name')}' (Influence: {fac_data.get('influence')}).
        Description: {fac_data.get('description', '')}
        
        Generate a strictly formatted JSON response giving a primary and secondary goal. 
        It must align with their identity.
        {{
            "primary_goal": "Conquer the northern river",
            "secondary_goal": "Smuggle magical artifacts"
        }}
        """
        system_prompt = "You are a World Faction Generator. Return valid JSON only."
        
        try:
            res = await self.llm.generate_text(prompt, task_type="memory", system_prompt=system_prompt)
            clean_json = res.strip().replace("```json", "").replace("```", "")
            goals = json.loads(clean_json)
            
            patch = {
                "primary_goal": goals.get("primary_goal"),
                "secondary_goal": goals.get("secondary_goal")
            }
            return await self.state_manager.apply_patch(faction_id, patch, event_type="goals_update", description="New faction goals set")
        except Exception as e:
            print(f"Goal Generation error: {e}")
            return False

    async def process_behavior(self, faction_id: str):
        """
        CO-11: Faction Behavior Model
        Determines an action to take over a time tick based on aggression and risk tolerance.
        Returns a description of the planned behavior.
        """
        faction = await self.query_api.get_entity_by_id(faction_id)
        if not faction:
            return None
            
        fac_data = faction.get("properties", {})
        aggression = fac_data.get("aggression_level", 50)
        risk_tolerance = fac_data.get("risk_tolerance", 50)
        
        # Simple heuristic or rule-based behavior
        if aggression > 75 and risk_tolerance > 75:
            tactics = "Aggressive expansion, open warfare."
        elif aggression > 50 and risk_tolerance > 25:
            tactics = "Sabotage, hostile takeovers."
        else:
            tactics = "Diplomacy, espionage, trade manipulation."
            
        return f"Faction '{fac_data.get('name')}' intends to pursue goals via: {tactics}"
