from typing import Dict, Any, List
from .query import WorldQueryAPI

class MetricsAggregator:
    """
    WS-40: Global Stability Index
    WS-41: Regional State Aggregator
    (Refactored for Graph-Native API)
    """
    def __init__(self, query_api: WorldQueryAPI):
        self.query_api = query_api

    async def calculate_regional_stability(self, region_id: str) -> int:
        """
        WS-41: Aggregates metrics per region.
        A region's stability is average of its own baseline and its children's stability.
        """
        region_node = await self.query_api.get_entity_by_id(region_id)
        if not region_node:
            return 50 # Neutral default
        
        region_data = region_node.get("properties", {})
        children_nodes = await self.query_api.get_children(region_id)
        
        scores = [region_data.get("stability", 50)]
        for child_node in children_nodes:
            scores.append(child_node.get("properties", {}).get("stability", 50))
            
        agg_score = sum(scores) // len(scores)
        
        # Tension penalty
        base_tension = region_data.get("tension", 0)
        agg_score = max(0, min(100, agg_score - (base_tension // 4)))
        
        return agg_score

    async def update_global_stability(self) -> int:
        """
        WS-40: Calculate overall world stability via Continent aggregation.
        """
        continents_nodes = await self.query_api.get_entities_by_type("continent")
        
        if not continents_nodes:
            return 50

        total_stability = 0
        for continent_node in continents_nodes:
            score = await self.calculate_regional_stability(continent_node.get("id"))
            total_stability += score
            
        global_score = total_stability // len(continents_nodes)
        
        # Update World entity (This should ideally be done via the manager, 
        # but this class handles the aggregation logic)
        return global_score
