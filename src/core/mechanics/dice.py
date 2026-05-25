import random
from typing import Dict, Any

class DiceEngine:
    def __init__(self):
        pass

    def roll(self, sides: int = 20, modifier: int = 0) -> Dict[str, Any]:
        """
        Rolls a die and returns structured analysis (GP-A1).
        Supports d4 through d20 logic.
        """
        valid_sides = [4, 6, 8, 10, 12, 20, 100]
        if sides not in valid_sides:
            sides = 20 # Fallback default
            
        base_roll = random.randint(1, sides)
        total = base_roll + modifier
        
        # GP-A2: Critical Outcome
        is_critical_success = (sides == 20 and base_roll == 20)
        is_critical_failure = (sides == 20 and base_roll == 1)
        
        return {
            "sides": sides,
            "base": base_roll,
            "modifier": modifier,
            "total": total,
            "is_critical_success": is_critical_success,
            "is_critical_failure": is_critical_failure
        }
