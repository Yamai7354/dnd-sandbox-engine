import json
from typing import Dict, Any, Optional
from ..llm_client import ModelRouter

class WorldRuleValidator:
    """
    WS-20: World Rule Validator (Semantic via Mistral)
    WS-21: Referential Integrity Checker
    WS-22: Conflict Detection System
    """
    def __init__(self, manager):
        self.manager = manager # WorldStateManager
        self.router = ModelRouter()

    async def validate_update(self, entity_id: str, full_data: Dict[str, Any], patch_data: Dict[str, Any]) -> bool:
        """
        WS-20, WS-22: Semantic validation using Mistral 7B on MacBook.
        Checks for lore consistency and logic violations.
        """
        
        # Hardcoded constraints (Fast check before LLM)
        if full_data.get("status") == "destroyed" and patch_data.get("resources", 0) > 0:
            return False

        # Semantic Validation via LLM
        prompt = f"""
        Analyze this proposed update for a D&D World State entity.
        Entity ID: {entity_id}
        Current Data: {json.dumps(full_data, indent=2)}
        Proposed Changes: {json.dumps(patch_data, indent=2)}

        Determine if this change violates world logic, physics, or established theme (CO-61 Compliance).
        Check for Conflict Sanity (CO-60): e.g., A peaceful faction shouldn't start a war without high tension or a valid triggering event.
        Check Item Rules (IG-40): Do not allow items containing tech or magic that exceeds the faction's capabilities.
        Example violations: 
        - Adding magic to a 'no-magic' zone. Luclian technology appearing in a wild-magic forest without justification.
        - Increasing population of a 'ghost town'.
        - A pacifist faction suddenly selecting 'Open Warfare' as a preferred tactic.
        - A primitive goblin tribe suddenly forging a 'Plasma Rifle'.
        
        Return ONLY a JSON object in this format:
        {{
            "valid": bool,
            "reason": "explanation if invalid, else empty"
        }}
        """

        system_prompt = "You are a World State Consistency Engine. Ensure updates follow the laws of physics and lore focus."
        
        try:
            response_text = await self.router.generate_text(prompt, task_type="memory", system_prompt=system_prompt)
            # Try to parse JSON from response
            # Sometimes LLMs wrap in markdown code blocks
            clean_json = response_text.strip().replace("```json", "").replace("```", "")
            result = json.loads(clean_json)
            
            if not result.get("valid", True):
                print(f"Validation Reject [{entity_id}]: {result.get('reason')}")
                return False
            return True
        except Exception as e:
            print(f"Validation Error: {e}. Defaulting to True to prevent system lock.")
            return True

    def check_referential_integrity(self, entity_id: str, is_delete: bool = False) -> bool:
        """
        WS-21: Ensure no dangling IDs.
        """
        # For graph-native, this often involves checking if the node has outgoing edges 
        # that would become invalid. In Neo4j, edges are deleted automatically if nodes are deleted 
        # but we might want to block deletion of a 'Continent' if 'Countries' exist.
        
        # This will be implemented using MGL queries in the future.
        return True
