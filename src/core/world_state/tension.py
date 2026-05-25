from typing import List, Dict, Any
from .query import WorldQueryAPI
from .manager import WorldStateManager

class TensionEngine:
    """
    Handling Epic CO-3: Tension & Conflict Engine
    Calculates tension metrics and triggers conflict events.
    """
    def __init__(self, query_api: WorldQueryAPI, state_manager: WorldStateManager):
        self.query_api = query_api
        self.state_manager = state_manager

    async def calculate_tension(self, region_id: str) -> int:
        """
        CO-20: Tension Calculator
        Inputs: resource scarcity, faction hostility, stability.
        """
        region_node = await self.query_api.get_entity_by_id(region_id)
        if not region_node:
            return 0
            
        region = region_node.get("properties", {})
        stability = region.get("stability", 50)
        threat_level = region.get("threat_level", 0)
        
        # Scarcity factor
        resources = region.get("resources", {})
        scarcity = 0
        if resources:
            scarcity_values = [100 - r.get("amount", 100) for r in resources.values()]
            if scarcity_values:
                scarcity = sum(scarcity_values) / len(scarcity_values)
                
        # Basic formula
        tension = (threat_level * 0.4) + (scarcity * 0.4) + ((100 - stability) * 0.2)
        
        return int(max(0, min(100, tension)))

    async def check_and_trigger_conflicts(self, region_id: str, current_tension: int):
        """
        CO-21: Conflict Trigger System
        Creates events based on tension thresholds.
        """
        if current_tension < 50:
            return # Stable
            
        event_desc = None
        event_impact = 0
        
        if current_tension >= 90:
            event_desc = "Open riots, faction warfare, or catastrophic resource failure."
            event_impact = -20
        elif current_tension >= 70:
            event_desc = "Strikes, smuggling rings, heightened guard brutality."
            event_impact = -10
        elif current_tension >= 50:
            event_desc = "General unrest, hoarding, minor skirmishes."
            event_impact = -5
            
        if event_desc:
            # Drop stability as a consequence
            region_node = await self.query_api.get_entity_by_id(region_id)
            if region_node:
                current_stability = region_node["properties"].get("stability", 50)
                new_stability = max(0, current_stability + event_impact)
                
                await self.state_manager.apply_patch(
                    region_id, 
                    {"stability": new_stability, "tension": current_tension}, 
                    event_type="conflict_triggered", 
                    description=event_desc
                )
