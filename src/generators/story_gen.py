"""
GEN-2: Story Generator (Expanded)
Multi-arc narrative engine with 3-act structure management.
"""
import json
from typing import Optional, List, Dict, Any
from .base import BaseGenerator
from core.world_state.schema import create_entity_id, EntityType


class StoryGenerator(BaseGenerator):
    """
    Manages multi-arc narrative threads with 3-act structures.
    Arcs are seeded from world tension + faction goals and progress
    based on player decisions tracked in the JournalEngine.
    """

    def __init__(self, vault, router, state_manager=None):
        super().__init__(vault, router, state_manager)
        self.active_arcs: List[Dict[str, Any]] = []

    async def generate_arc(self, world_context: str, faction_goals: str = "",
                           tension_level: int = 50, player_decisions: str = "") -> Optional[dict]:
        """
        GEN-2.2: Creates a 3-act story arc seeded from current world state.
        """
        prompt = f"""
        Design a 3-act story arc for a D&D campaign based on:
        World Context: {world_context}
        Active Faction Goals: {faction_goals}
        Current Tension Level: {tension_level}/100
        Recent Player Decisions: {player_decisions}

        Return strictly formatted JSON:
        - "title": Arc title (dramatic and evocative)
        - "theme": Core thematic conflict (e.g., "betrayal", "redemption", "survival")
        - "act_1": object with "title", "description" (setup — introduce the conflict)
        - "act_2": object with "title", "description" (confrontation — escalate stakes)
        - "act_3": object with "title", "description" (resolution — climax and aftermath)
        - "key_npcs": list of NPC names central to this arc
        - "tension_trigger": What world event could trigger this arc
        - "resolution_type": "combat", "diplomacy", "investigation", or "moral_choice"
        """

        system_prompt = "You are a master D&D narrative architect. Return strictly formatted JSON only."

        try:
            res = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
            clean = res.strip().replace("```json", "").replace("```", "")
            data = json.loads(clean)

            arc_id = create_entity_id(EntityType.STORY_ARC)

            arc = {
                "id": arc_id,
                "entity_type": EntityType.STORY_ARC.value,
                "name": data.get("title", "Unnamed Arc"),
                "theme": data.get("theme", ""),
                "act": 1,
                "acts": {
                    "1": data.get("act_1", {}),
                    "2": data.get("act_2", {}),
                    "3": data.get("act_3", {}),
                },
                "key_npcs": data.get("key_npcs", []),
                "tension_trigger": data.get("tension_trigger", ""),
                "resolution_type": data.get("resolution_type", "combat"),
                "status": "active",
            }

            self.active_arcs.append(arc)

            # --- Phase 7: Graph Persistence ---
            if self.state_manager:
                await self.state_manager.apply_patch(
                    entity_id=arc_id,
                    patch_data=arc,
                    source="generator",
                    event_type="create",
                    description=f"Story Arc '{arc['name']}' initialized."
                )

            return arc

        except Exception as e:
            print(f"StoryGenerator arc error: {e}")
            return None

    async def advance_arc(self, arc_id: str) -> Optional[dict]:
        """GEN-2.2: Progress the arc to the next act."""
        for arc in self.active_arcs:
            if arc["id"] == arc_id:
                if arc["act"] < 3:
                    arc["act"] += 1
                    status = "active"
                else:
                    arc["status"] = "resolved"
                    status = "resolved"
                
                # Update Graph
                if self.state_manager:
                    await self.state_manager.apply_patch(
                        entity_id=arc_id,
                        patch_data={"act": arc["act"], "status": arc["status"]},
                        event_type="update",
                        description=f"Story Arc '{arc['name']}' advanced to Act {arc['act']}."
                    )
                
                return {"id": arc_id, "new_act": arc["act"], "status": status}
        return None

    async def resolve_arc(self, arc_id: str) -> Optional[dict]:
        """GEN-2.2: Force-resolve an arc."""
        for arc in self.active_arcs:
            if arc["id"] == arc_id:
                arc["status"] = "resolved"
                
                # Update Graph
                if self.state_manager:
                    await self.state_manager.apply_patch(
                        entity_id=arc_id,
                        patch_data={"status": "resolved"},
                        event_type="update",
                        description=f"Story Arc '{arc['name']}' resolved."
                    )
                
                return {"id": arc_id, "status": "resolved", "title": arc["name"]}
        return None

    def get_active_arcs(self) -> List[dict]:
        return [a for a in self.active_arcs if a["status"] == "active"]

    def get_current_arc_context(self) -> str:
        """GEN-2.3: Generate injectable context for the DM engine."""
        active = self.get_active_arcs()
        if not active:
            return "No active story arcs."

        parts = ["=== ACTIVE STORY ARCS ==="]
        for arc in active:
            current_act = arc["acts"].get(str(arc["act"]), {})
            parts.append(f"- [{arc['name']}] Act {arc['act']}: {current_act.get('title', 'Unknown')}")
            parts.append(f"  Theme: {arc['theme']} | Resolution: {arc['resolution_type']}")
            parts.append(f"  Description: {current_act.get('description', '')[:150]}")
        return "\n".join(parts)

    async def generate_response(self, player_input: str, location_context: str, history: List[str]) -> str:
        """Legacy compatibility: basic storytelling response."""
        system_prompt = (
            "You are an expert tabletop Dungeon Master narrating an immersive D&D campaign.\n"
            "Respond to the player's actions dynamically. Adhere strictly to the world context provided."
        )
        history_str = "\n".join(history)
        arc_context = self.get_current_arc_context()

        prompt = f"""
        [WORLD CONTEXT]
        {location_context}

        [ACTIVE STORY ARCS]
        {arc_context}

        [CONVERSATION HISTORY]
        {history_str}

        [PLAYER ACTION]
        {player_input}
        """
        response = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
        return response
