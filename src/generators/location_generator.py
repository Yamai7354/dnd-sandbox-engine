"""
LocationGenerator — generates map locations and dungeon room descriptions via LLM.

Inherits from BaseGenerator (vault, router, state_manager).
Used by POST /api/map/generate and POST /api/map/dungeon/{id}/describe.
"""
import json
from .base import BaseGenerator


class LocationGenerator(BaseGenerator):

    async def generate_location(
        self,
        region_context: str,
        nearby_names: list,
        kind: str = "wilderness",
        danger_level: int = 2,
        x: int = 0,
        y: int = 0,
        genre: str = "",
    ) -> dict:
        """
        Ask the LLM to invent a new map location.
        Returns a dict ready to pass directly to MapEngine.create_location().
        """
        nearby_str = ", ".join(nearby_names) if nearby_names else "none known yet"
        genre_line = f"Campaign genre / tone: {genre}" if genre else ""

        prompt = f"""You are building a location for a D&D sandbox world.

Location type: {kind}
Danger level: {danger_level}/5  (1=safe, 5=catastrophic)
Grid coordinates: ({x}, {y})
Nearby locations: {nearby_str}
{genre_line}
Region context: {region_context}

Create a compelling, specific {kind} location. Return ONLY valid JSON:
{{
  "name": "evocative location name (no generic fantasy clichés)",
  "description": "2-3 sentences that paint a vivid picture for the DM",
  "atmosphere": "one sentence of mood / sensory detail",
  "notable_features": ["feature1", "feature2", "feature3"],
  "rumors": ["one rumor NPCs in nearby settlements might spread about this place"],
  "threats": [
    {{
      "name": "threat name",
      "kind": "patrol|ambush|lair|boss",
      "strength": 2,
      "description": "brief description"
    }}
  ],
  "treasure_hints": ["what valuables might be found here"]
}}"""

        raw = await self.router.generate_text(
            prompt,
            task_type="logic",
            system_prompt="You are a D&D world builder. Return only valid compact JSON with no extra text.",
        )
        clean = raw.strip().removeprefix("```json").removesuffix("```").strip()
        data  = json.loads(clean)
        data.update({
            "kind":        kind,
            "x":           x,
            "y":           y,
            "danger_level": danger_level,
            "discovered":   True,
            "accessible":   True,
        })
        return data

    async def generate_dungeon_descriptions(
        self,
        dungeon_name: str,
        dungeon_description: str,
        rooms: list,
    ) -> list:
        """
        Add LLM-written descriptions to procedurally generated dungeon rooms.
        Modifies rooms in-place and returns them.
        """
        rooms_summary = "\n".join(
            f"  {r['id']}: {r['room_type']} at grid ({r['x']},{r['y']}), floor {r['floor']}"
            + (", has treasure chest" if r.get("has_treasure") else "")
            + (", contains a trap"    if r.get("has_trap")     else "")
            + (", boss chamber"       if r.get("room_type") == "boss" else "")
            for r in rooms
        )

        prompt = f"""Dungeon: {dungeon_name}
Overview: {dungeon_description}

Rooms to describe:
{rooms_summary}

Write a unique 1-2 sentence atmospheric description for each room that fits its type.
Return ONLY valid JSON mapping room_id → description string:
{{
  "<room_id>": "description",
  ...
}}"""

        try:
            raw   = await self.router.generate_text(
                prompt,
                task_type="logic",
                system_prompt="You are a D&D dungeon master. Return only valid compact JSON.",
            )
            clean = raw.strip().removeprefix("```json").removesuffix("```").strip()
            descriptions = json.loads(clean)
            for room in rooms:
                if room["id"] in descriptions:
                    room["description"] = descriptions[room["id"]]
        except Exception as e:
            print(f"[LocationGenerator] dungeon description failed: {e}")

        return rooms
