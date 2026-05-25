"""
GP-B30: Skill Check Engine
GP-B31: Difficulty Scaling System
"""
from typing import Dict, Any
from .dice import DiceEngine


class DifficultyTier:
    TRIVIAL = 5
    EASY = 8
    MEDIUM = 12
    HARD = 15
    VERY_HARD = 18
    NEARLY_IMPOSSIBLE = 22

    LABELS = {
        5: "Trivial",
        8: "Easy",
        12: "Medium",
        15: "Hard",
        18: "Very Hard",
        22: "Nearly Impossible",
    }


class SkillCheckEngine:
    """
    Resolves player actions by combining dice roll + stat modifier against a difficulty class (DC).
    """

    def __init__(self):
        self.dice = DiceEngine()

    def check(self, stat_modifier: int = 0, difficulty: int = 12,
              advantage: bool = False, disadvantage: bool = False) -> Dict[str, Any]:
        """
        GP-B30: Perform a skill check.

        Args:
            stat_modifier: The player's relevant stat bonus
            difficulty: The DC (difficulty class) threshold
            advantage: Roll 2d20 and take the higher
            disadvantage: Roll 2d20 and take the lower
        """
        roll_1 = self.dice.roll(sides=20)
        roll_2 = self.dice.roll(sides=20) if (advantage or disadvantage) else None

        if advantage and roll_2:
            chosen = roll_1 if roll_1["base"] >= roll_2["base"] else roll_2
        elif disadvantage and roll_2:
            chosen = roll_1 if roll_1["base"] <= roll_2["base"] else roll_2
        else:
            chosen = roll_1

        total = chosen["base"] + stat_modifier
        passed = total >= difficulty

        # Determine margin
        margin = total - difficulty
        tier_label = DifficultyTier.LABELS.get(difficulty, f"DC {difficulty}")

        return {
            "base_roll": chosen["base"],
            "modifier": stat_modifier,
            "total": total,
            "difficulty": difficulty,
            "difficulty_label": tier_label,
            "passed": passed,
            "margin": margin,
            "is_critical_success": chosen["is_critical_success"],
            "is_critical_failure": chosen["is_critical_failure"],
            "advantage_used": advantage,
            "disadvantage_used": disadvantage,
        }

    def scale_difficulty(self, base_dc: int, player_level: int = 1,
                         context_tension: int = 50) -> int:
        """
        GP-B31: Dynamically scale difficulty based on player level and world tension.
        Higher tension = harder checks. Higher level = slightly harder to keep challenge.
        """
        level_bump = max(0, (player_level - 1) // 3)  # +1 DC every 3 levels
        tension_bump = 1 if context_tension >= 70 else 0
        return min(base_dc + level_bump + tension_bump, 30)  # Cap at 30
