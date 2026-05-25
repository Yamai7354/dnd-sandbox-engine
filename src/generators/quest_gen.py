from typing import List, Dict, Any, Optional
import json
from core.llm_client import ModelRouter
from core.world_state.query import WorldQueryAPI
from core.world_state.manager import WorldStateManager
from core.world_state.schema import create_entity_id, EntityType

class OpportunityGenerator:
    """
    Handling Epic CO-4: Emergent Quest Generator
    (CO-30 Opportunity, CO-31 Context Builder, CO-32 Prioritization)
    """
    def __init__(self, query_api: WorldQueryAPI, state_manager: WorldStateManager):
        self.router = ModelRouter()
        self.query_api = query_api
        self.state_manager = state_manager
        self.max_quests_per_region = 3

    async def _get_active_quests(self) -> List[Dict[str, Any]]:
        return await self.query_api.get_entities_by_type("quest_opportunity")

    async def generate_opportunity(self, region_id: str, conflict_context: str) -> Optional[str]:
        """
        CO-30 & CO-31: Generate a side-quest hook based on tension.
        """
        # CO-32: Prioritization / Spam limit check
        all_quests = await self._get_active_quests()
        if len(all_quests) >= self.max_quests_per_region:
            return None # Prevent spam
            
        region = await self.query_api.get_entity_by_id(region_id)
        if not region:
            return None
            
        region_data = region.get("properties", {})
        
        prompt = f"""
        Region: {region_data.get('name')} (Instability conflict detected: {conflict_context})
        
        Generate a localized Quest Opportunity. Provide a strictly formatted JSON response outlining:
        - target_who: brief string (who is involved/hiring)
        - task_what: brief string (what needs doing)
        - lore_why: brief string (why it matters)
        
        Example:
        {{
            "target_who": "The Local Bakers Guild",
            "task_what": "Smuggle flour past the corrupted guards",
            "lore_why": "If not, the district starves within a week."
        }}
        """
        system_prompt = "You are a D&D Quest Hook Generator. Return valid JSON only."
        
        try:
            res = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
            clean_json = res.strip().replace("```json", "").replace("```", "")
            quest = json.loads(clean_json)
            
            quest_id = create_entity_id(EntityType.QUEST_OPPORTUNITY)
            patch = {
                "id": quest_id,
                "entity_type": EntityType.QUEST_OPPORTUNITY.value,
                "name": f"Opportunity in {region_data.get('name')}",
                "who_involved": [quest.get("target_who")],
                "what_needed": quest.get("task_what"),
                "why_matters": quest.get("lore_why"),
                "priority": 1,
                "status": "open"
            }
            
            await self.state_manager.apply_patch(quest_id, patch, parent_id=region_id, event_type="quest_created", description="New opportunity emerged")
            return quest_id
            
        except Exception as e:
            print(f"Quest Generator error: {e}")
            return None
