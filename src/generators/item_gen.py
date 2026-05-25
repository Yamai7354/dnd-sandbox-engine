import json
from typing import Dict, Any, Optional
from core.llm_client import ModelRouter
from core.world_state.manager import WorldStateManager
from core.world_state.schema import create_entity_id, EntityType

class ItemGenerator:
    """
    Handling Epic IG-1 to IG-9: The Item Core System
    """
    def __init__(self, state_manager: WorldStateManager):
        self.router = ModelRouter()
        self.state_manager = state_manager

    async def generate_item(self, category: str, origin_context: str, owner_id: Optional[str] = None) -> Optional[str]:
        """
        Produces a dynamically balanced Item, Weapon, or Armor.
        Category: 'weapon', 'armor', or 'utility'.
        """
        prompt = f"""
        Generate a unique fantasy {category} originating from the following context:
        Origin Context: {origin_context}
        
        Ensure mechanics are properly balanced.
        - Weapons MUST have tradeoffs (heavy, slow).
        - Armor MUST have mobility penalties if heavy.
        - Utility items MUST have usage limits or charges.
        
        Provide a strictly formatted JSON response containing:
        - "name": Context-aware name
        - "rarity": Common, Uncommon, Rare, Legendary
        - "condition": New, Used, Damaged, Broken
        - "description": Visual and historical description
        - "narrative_hook": 2 sentences explaining who made it and why
        
        If category is weapon:
        - "damage_value": e.g., 'High', 'Moderate', 'Low' (Semantic Tags)
        - "damage_type": e.g., 'slashing'
        - "tradeoffs": list of strings
        
        If category is armor:
        - "defense_value": e.g., 'High Defense', 'Moderate Defense' (Semantic Tags)
        - "mobility_penalty": e.g., 'disadvantage on stealth'
        
        If category is utility:
        - "effect": what it does
        - "charges": integer limit
        """
        
        system_prompt = "You are a D&D Item Forger. You return strictly formatted JSON mapping directly to the requested fields."
        
        try:
            # We use story model (Desktop) for robust narrative + stats blending
            res = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
            clean_json = res.strip().replace("```json", "").replace("```", "")
            item_data = json.loads(clean_json)
            
            item_id = create_entity_id(EntityType.ITEM)
            patch = {
                "id": item_id,
                "entity_type": EntityType.ITEM.value,
                "item_category": category,
                "name": item_data.get("name"),
                "rarity": item_data.get("rarity"),
                "condition": item_data.get("condition", "Used"),
                "description": item_data.get("description"),
                "narrative_hook": item_data.get("narrative_hook"),
                "origin_faction": origin_context,
            }
            
            if category == "weapon":
                patch.update({
                    "damage_value": item_data.get("damage_value", "Low"),
                    "damage_type": item_data.get("damage_type", "bludgeoning"),
                    "tradeoffs": item_data.get("tradeoffs", []),
                })
            elif category == "armor":
                patch.update({
                    "defense_value": item_data.get("defense_value", "Low Defense"),
                    "mobility_penalty": item_data.get("mobility_penalty", "none"),
                })
            elif category == "utility":
                patch.update({
                    "effect": item_data.get("effect", ""),
                    "charges": item_data.get("charges", 1),
                })
                
            # Submit to Neo4j Graph
            # IG-80 Distribution: Assign to parent owner if provided
            await self.state_manager.apply_patch(
                item_id, 
                patch, 
                parent_id=owner_id, 
                event_type="item_created", 
                description=f"Generated {category}: {patch['name']}"
            )
            
            # Note: For IG-80 edges, we explicitly designate this as a [:POSSESSES] relationship 
            # instead of a generic containment node when bridging to the user's Knowledge Graph Lib.
            
            return item_id
            
        except Exception as e:
            print(f"Item Generator error: {e}")
            return None
