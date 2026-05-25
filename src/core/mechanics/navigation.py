"""
GP-B1: Movement System
GP-B2: Travel Time System
GP-B3: Encounter Trigger System
"""
import random
from typing import Dict, Any, Optional, List
from .dice import DiceEngine


class NavigationEngine:
    """
    Handles player movement between locations, travel time simulation,
    and random encounter triggers during transit.
    """

    # Base travel times in hours between location types
    TRAVEL_TIMES = {
        ("settlement", "settlement"): 4,
        ("settlement", "dungeon"): 6,
        ("district", "district"): 2,
        ("district", "settlement"): 3,
        ("country", "country"): 24,
    }

    # Encounter chance by region tension level
    ENCOUNTER_THRESHOLDS = {
        "low": 0.10,       # 10% chance
        "medium": 0.25,    # 25% chance
        "high": 0.50,      # 50% chance
        "critical": 0.75,  # 75% chance
    }

    def __init__(self, monster_gen=None):
        self.dice = DiceEngine()
        self.monster_gen = monster_gen
        self.player_location: str = "unknown"

    async def move_to(self, destination: str, destination_type: str = "settlement",
                origin_type: str = "settlement", region_tension: int = 50) -> Dict[str, Any]:
        """
        Move the player from current location to a new destination.
        Returns travel result including time elapsed and any encounters.
        """
        previous = self.player_location
        self.player_location = destination

        # Calculate travel time (GP-B2)
        travel_hours = self._calculate_travel_time(origin_type, destination_type)

        # Check for encounters during travel (GP-B3)
        encounter = await self._check_encounter(region_tension)

        return {
            "previous_location": previous,
            "new_location": destination,
            "travel_hours": travel_hours,
            "encounter_triggered": encounter is not None,
            "encounter": encounter,
        }

    def _calculate_travel_time(self, origin_type: str, dest_type: str) -> int:
        """GP-B2: Calculate travel time based on location types."""
        key = (origin_type, dest_type)
        reverse_key = (dest_type, origin_type)
        base = self.TRAVEL_TIMES.get(key, self.TRAVEL_TIMES.get(reverse_key, 8))

        # Add slight randomness (±25%)
        variance = random.uniform(0.75, 1.25)
        return max(1, round(base * variance))

    async def _check_encounter(self, tension: int) -> Optional[Dict[str, Any]]:
        """GP-B3: Roll for a random encounter based on regional tension."""
        if tension >= 75:
            tier = "critical"
        elif tension >= 50:
            tier = "high"
        elif tension >= 25:
            tier = "medium"
        else:
            tier = "low"

        threshold = self.ENCOUNTER_THRESHOLDS[tier]
        roll = random.random()

        if roll < threshold:
            # Encounter triggered — generate via MonsterGenerator (GEN-3.4)
            encounter_type = random.choice([
                "bandit_ambush", "wild_creature", "merchant_caravan",
                "patrol_checkpoint", "natural_hazard", "mysterious_stranger"
            ])
            
            difficulty_tier = "Medium"
            if tension >= 75: difficulty_tier = "Hard"
            elif tension < 25: difficulty_tier = "Easy"

            # Roll severity
            severity_roll = self.dice.roll(sides=20)
            
            result = {
                "type": encounter_type,
                "severity": severity_roll["total"],
                "is_critical": severity_roll["is_critical_success"],
                "tension_tier": tier,
                "creature": None
            }

            # If it's a creature encounter, generate the entity
            if self.monster_gen and encounter_type in ["bandit_ambush", "wild_creature"]:
                result["creature"] = await self.monster_gen.generate_monster(
                    region=self.player_location,
                    difficulty_tier=difficulty_tier,
                    encounter_type=encounter_type
                )
            
            return result
        return None
