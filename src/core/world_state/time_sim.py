from typing import Dict, Any, List
from .query import WorldQueryAPI
from .manager import WorldStateManager
from .tension import TensionEngine
from .factions import FactionManager

class TimeSimulation:
    """
    Handling Epic CO-5: Simulation Loop
    (CO-40 Time Step Engine, CO-41 Event Resolution System)
    """
    def __init__(self, query_api: WorldQueryAPI, state_manager: WorldStateManager):
        self.query_api = query_api
        self.state_manager = state_manager
        self.tension_engine = TensionEngine(query_api, state_manager)
        self.faction_manager = FactionManager(query_api, state_manager)

    async def _resolve_faction_turn(self):
        factions = await self.query_api.get_entities_by_type("faction")
        if not factions:
            return
        for fac in factions:
            faction_id = fac.get("properties", {}).get("id", "")
            if not faction_id:
                continue
            action = await self.faction_manager.process_behavior(faction_id)
            if action:
                await self.state_manager.broadcast_log(faction_id, {}, "time_sim", "faction_action", action)

    async def _resolve_community_tension_turn(self):
        settlements = await self.query_api.get_entities_by_type("settlement")
        if not settlements:
            return
        for stl in settlements:
            stl_id = stl.get("properties", {}).get("id", "")
            if not stl_id:
                continue
            t_score = await self.tension_engine.calculate_tension(stl_id)
            await self.tension_engine.check_and_trigger_conflicts(stl_id, t_score)

    async def increment_time(self, days: int = 1):
        """
        CO-40: Advance world time tracking.
        Triggers simulation sub-systems.
        """
        worlds = await self.query_api.get_entities_by_type("world")
        if not worlds:
            return 0
            
        w_data = worlds[0].get("properties", {})
        world_id = worlds[0]["id"]
        current_tick = w_data.get("global_tick", 0)
        new_tick = current_tick + days
        self.state_manager.reset_tick_events()
        
        # 1. Update World clock
        await self.state_manager.apply_patch(world_id, {"global_tick": new_tick}, event_type="time_advance", description=f"Time advanced to {new_tick}")
        
        # 2. Advance Factions
        await self._resolve_faction_turn()
        
        # 3. Recalculate Tension & Trigger Events
        await self._resolve_community_tension_turn()
        
        return new_tick

    async def get_current_time(self) -> int:
        worlds = await self.query_api.get_entities_by_type("world")
        if worlds:
            return worlds[0].get("properties", {}).get("global_tick", 0)
        return 0
