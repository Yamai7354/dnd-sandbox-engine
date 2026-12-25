"""
Phase 10 — Turn-Based Combat Engine
CB-1: Combat state schema
CB-2: Initiative system
CB-3: Attack resolution
CB-4: Enemy AI (resolved in routes layer for LLM access)
CB-5: End conditions
CB-11: Boss encounter support
PG-1: XP award
PG-2: Level-up
PG-3: Skill progression
"""
import random
import uuid
from typing import Dict, Any, List, Optional

from core.mechanics.dice import DiceEngine

_dice = DiceEngine()

# Difficulty tier → combat stats + XP reward
_ENEMY_STATS: Dict[str, Dict[str, Any]] = {
    "Easy":   {"hp": 7,  "max_hp": 7,  "ac": 11, "attack_bonus": 2, "damage_sides": 4,  "xp": 50},
    "Medium": {"hp": 14, "max_hp": 14, "ac": 13, "attack_bonus": 4, "damage_sides": 6,  "xp": 200},
    "Hard":   {"hp": 28, "max_hp": 28, "ac": 15, "attack_bonus": 6, "damage_sides": 8,  "xp": 450},
    "Deadly": {"hp": 45, "max_hp": 45, "ac": 17, "attack_bonus": 8, "damage_sides": 10, "xp": 700},
}
_DEFAULT_ENEMY_STATS = _ENEMY_STATS["Medium"]

# XP required to reach each level (index = level, so index 2 = XP to reach level 2)
XP_THRESHOLDS = [
    0, 0, 300, 900, 2700, 6500, 14000, 23000,
    34000, 48000, 64000, 85000, 100000, 120000,
    140000, 165000, 195000, 225000, 265000, 305000, 355000,
]

# Hit dice per class for level-up HP rolls
_CLASS_HIT_DIE: Dict[str, int] = {
    "Barbarian": 12, "Fighter": 10, "Paladin": 10, "Ranger": 10,
    "Bard": 8, "Cleric": 8, "Druid": 8, "Monk": 8, "Rogue": 8, "Warlock": 8,
    "Sorcerer": 6, "Wizard": 6,
}

# Spellcasting class tiers
_FULL_CASTERS = {"Wizard", "Sorcerer", "Warlock", "Bard", "Cleric", "Druid"}
_HALF_CASTERS = {"Paladin", "Ranger"}
_SPELL_STAT: Dict[str, str] = {
    "Wizard": "intelligence", "Sorcerer": "charisma", "Warlock": "charisma",
    "Bard": "charisma", "Cleric": "wisdom", "Druid": "wisdom",
    "Paladin": "charisma", "Ranger": "wisdom",
}

# Skill → governing stat for PG-3
_SKILL_STAT: Dict[str, str] = {
    "athletics": "strength", "acrobatics": "dexterity", "stealth": "dexterity",
    "perception": "wisdom", "persuasion": "charisma", "deception": "charisma",
    "arcana": "intelligence", "history": "intelligence", "survival": "wisdom",
    "medicine": "wisdom", "intimidation": "charisma", "insight": "wisdom",
    "sleight of hand": "dexterity", "investigation": "intelligence",
    "nature": "intelligence", "religion": "intelligence", "animal handling": "wisdom",
    "performance": "charisma",
}


def _roll_damage(sides: int, modifier: int = 0, double_dice: bool = False) -> int:
    if double_dice:
        return random.randint(1, sides) + random.randint(1, sides) + modifier
    return random.randint(1, sides) + modifier


class CombatEngine:
    """
    Manages a single combat session from start to end conditions.
    Pure Python / no async — combat state is a plain dict for SQLite persistence.
    LLM calls for enemy narration happen in the routes layer (CB-4).
    """

    # ------------------------------------------------------------------
    # CB-1/CB-2: Combat initialisation
    # ------------------------------------------------------------------

    def _build_player_participant(
        self,
        character: Dict[str, Any],
        equipped_weapon: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        mods = character.get("stat_modifiers", {})
        damage_sides = 6
        if equipped_weapon:
            dice_str = equipped_weapon.get("damage_dice", "1d6")
            try:
                damage_sides = int(dice_str.split("d")[-1])
            except (ValueError, IndexError):
                damage_sides = 6
        return {
            "id": "player",
            "name": character.get("name", "Hero"),
            "is_player": True,
            "hp": character.get("hp", 10),
            "max_hp": character.get("max_hp", 10),
            "ac": character.get("ac", 10),
            "attack_bonus": mods.get("strength", 0),
            "damage_sides": damage_sides,
            "dex_modifier": mods.get("dexterity", 0),
            "status_effects": [],
        }

    def _build_enemy_participant(self, monster: Dict[str, Any], boss: bool = False) -> Dict[str, Any]:
        difficulty = monster.get("challenge_rating", "Medium")
        base = dict(_ENEMY_STATS.get(difficulty, _DEFAULT_ENEMY_STATS))
        hp = base["hp"] * 3 if boss else base["hp"]
        return {
            "id": monster.get("id", str(uuid.uuid4())),
            "name": ("⚑ " if boss else "") + monster.get("name", "Monster"),
            "is_player": False,
            "hp": hp,
            "max_hp": hp,
            "ac": base["ac"],
            "attack_bonus": base["attack_bonus"],
            "damage_sides": base["damage_sides"],
            "dex_modifier": 0,
            "xp_value": base["xp"] * (3 if boss else 1),
            "loot_description": monster.get("loot_description", ""),
            "faction_id": monster.get("faction_id", ""),
            "status_effects": [],
        }

    def start_combat(
        self,
        enemies: List[Dict[str, Any]],
        character: Dict[str, Any],
        boss_index: Optional[int] = None,
        equipped_weapon: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """CB-2: Roll initiative for all participants. boss_index marks which enemy is a boss."""
        participants: Dict[str, Any] = {}

        player = self._build_player_participant(character, equipped_weapon)
        player_init = _dice.roll(sides=20, modifier=player["dex_modifier"])
        player["initiative"] = player_init["total"]
        participants["player"] = player

        for i, enemy in enumerate(enemies):
            part = self._build_enemy_participant(enemy, boss=(i == boss_index))
            init_roll = _dice.roll(sides=20, modifier=part["dex_modifier"])
            part["initiative"] = init_roll["total"]
            participants[part["id"]] = part

        # Sort by initiative (desc), ties broken by dex_modifier then random
        sorted_ids = sorted(
            participants.keys(),
            key=lambda pid: (
                participants[pid]["initiative"],
                participants[pid]["dex_modifier"],
                random.random(),
            ),
            reverse=True,
        )

        initiative_summary = ", ".join(
            f"{participants[pid]['name']} ({participants[pid]['initiative']})"
            for pid in sorted_ids
        )

        return {
            "combat_id": f"CMB-{uuid.uuid4().hex[:6].upper()}",
            "round": 1,
            "turn_order": sorted_ids,
            "current_turn_index": 0,
            "current_turn": sorted_ids[0],
            "participants": participants,
            "log": [f"⚔️ Combat begins! Initiative: {initiative_summary}"],
            "status": "active",
        }

    # ------------------------------------------------------------------
    # CB-3: Attack resolution
    # ------------------------------------------------------------------

    def resolve_attack(
        self,
        attacker_id: str,
        target_id: str,
        combat_state: Dict[str, Any],
        weapon_damage_sides: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Roll to hit and damage. Handles crits and fumbles."""
        attacker = combat_state["participants"].get(attacker_id)
        target = combat_state["participants"].get(target_id)
        if not attacker or not target:
            return {"error": "Invalid attacker or target"}

        attack_bonus = attacker.get("attack_bonus", 0)
        damage_sides = weapon_damage_sides or attacker.get("damage_sides", 6)
        target_ac = target.get("ac", 10)

        hit_roll = _dice.roll(sides=20, modifier=attack_bonus)
        if "dodging" in target.get("status_effects", []):
            alt_roll = _dice.roll(sides=20, modifier=attack_bonus)
            if alt_roll["base"] < hit_roll["base"]:
                hit_roll = alt_roll
        is_crit = hit_roll["is_critical_success"]
        is_fumble = hit_roll["is_critical_failure"]
        hit = is_crit or (not is_fumble and hit_roll["total"] >= target_ac)

        damage = 0
        if hit:
            damage = max(1, _roll_damage(damage_sides, double_dice=is_crit))
            target["hp"] = max(0, target["hp"] - damage)

        dodged = "dodging" in target.get("status_effects", []) and not hit
        if is_crit:
            prefix = "💥 CRITICAL HIT! "
        elif is_fumble:
            prefix = "💀 FUMBLE! "
        elif dodged:
            prefix = "🛡 Dodged! "
        elif hit:
            prefix = "🎯 Hit! "
        else:
            prefix = "❌ Miss! "

        log_entry = (
            f"{prefix}{attacker['name']} → {target['name']}: "
            f"roll {hit_roll['base']}+{attack_bonus}={hit_roll['total']} vs AC {target_ac}"
        )
        if hit:
            log_entry += f", {damage} dmg (HP: {target['hp']}/{target['max_hp']})"
        combat_state["log"].append(log_entry)

        return {
            "hit": hit,
            "is_crit": is_crit,
            "is_fumble": is_fumble,
            "roll": hit_roll["base"],
            "total": hit_roll["total"],
            "damage": damage,
            "target_hp": target["hp"],
            "log": log_entry,
        }

    # ------------------------------------------------------------------
    # Turn management
    # ------------------------------------------------------------------

    def advance_turn(self, combat_state: Dict[str, Any]) -> str:
        """Move to the next living participant. Increments round on wrap-around."""
        order = combat_state["turn_order"]
        participants = combat_state["participants"]
        current_idx = combat_state["current_turn_index"]
        n = len(order)

        for step in range(1, n + 1):
            new_idx = (current_idx + step) % n
            pid = order[new_idx]
            if participants.get(pid, {}).get("hp", 0) > 0:
                if new_idx <= current_idx:
                    combat_state["round"] += 1
                combat_state["current_turn_index"] = new_idx
                combat_state["current_turn"] = pid
                return pid

        # All dead — check_combat_end will handle this
        return order[0]

    # ------------------------------------------------------------------
    # CB-5: End conditions
    # ------------------------------------------------------------------

    def check_combat_end(self, combat_state: Dict[str, Any]) -> Optional[str]:
        """Returns 'victory', 'defeat', or None."""
        participants = combat_state["participants"]
        player = participants.get("player", {})
        if player.get("hp", 0) <= 0:
            return "defeat"
        enemies_alive = [
            p for pid, p in participants.items()
            if pid != "player" and p.get("hp", 0) > 0
        ]
        return None if enemies_alive else "victory"

    def compute_xp_reward(self, combat_state: Dict[str, Any]) -> int:
        return sum(
            p.get("xp_value", 200)
            for pid, p in combat_state["participants"].items()
            if pid != "player"
        )

    # ------------------------------------------------------------------
    # PG-1/PG-2: XP and leveling
    # ------------------------------------------------------------------

    def award_xp(self, character: Dict[str, Any], xp_amount: int) -> Dict[str, Any]:
        """Add XP and check for level-up. Mutates character in-place."""
        character.setdefault("xp", 0)
        character.setdefault("level", 1)
        old_xp = character["xp"]
        character["xp"] += xp_amount
        level_up = self._apply_level_up(character)
        return {
            "xp_gained": xp_amount,
            "total_xp": character["xp"],
            "old_xp": old_xp,
            "level_up": level_up,
        }

    def _apply_level_up(self, character: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """PG-2: Level up if XP threshold crossed. Returns level-up info or None."""
        xp = character.get("xp", 0)
        level = character.get("level", 1)
        if level >= len(XP_THRESHOLDS) - 1:
            return None
        threshold = XP_THRESHOLDS[level + 1]
        if xp < threshold:
            return None

        new_level = level + 1
        con_mod = character.get("stat_modifiers", {}).get("constitution", 0)
        hit_die = _CLASS_HIT_DIE.get(character.get("character_class", "Fighter"), 8)
        hp_gain = max(1, random.randint(1, hit_die) + con_mod)

        character["level"] = new_level
        character["max_hp"] = character.get("max_hp", 10) + hp_gain
        character["hp"] = character["max_hp"]
        return {"new_level": new_level, "hp_gain": hp_gain, "threshold_next": XP_THRESHOLDS[min(new_level + 1, 20)]}

    # ------------------------------------------------------------------
    # PG-3: Skill progression
    # ------------------------------------------------------------------

    def track_skill_use(self, character: Dict[str, Any], skill: str, success: bool) -> Optional[int]:
        """On every 10th success in a skill, raise its governing stat modifier by 1 (max base+3)."""
        if not success:
            return None
        skill_key = skill.lower()
        character.setdefault("skill_uses", {})
        character["skill_uses"][skill_key] = character["skill_uses"].get(skill_key, 0) + 1
        uses = character["skill_uses"][skill_key]

        if uses % 10 != 0:
            return None

        governing_stat = _SKILL_STAT.get(skill_key)
        if not governing_stat:
            return None

        character.setdefault("stat_modifiers", {})
        base_class_mod = (character.get("stats", {}).get(governing_stat, 10) - 10) // 2
        cap = base_class_mod + 3
        current_mod = character["stat_modifiers"].get(governing_stat, base_class_mod)
        if current_mod < cap:
            character["stat_modifiers"][governing_stat] = current_mod + 1
            return current_mod + 1
        return None

    # ------------------------------------------------------------------
    # Spellcasting (CB-Spell)
    # ------------------------------------------------------------------

    def get_spell_info(self, character: Dict[str, Any]) -> Dict[str, Any]:
        char_class = character.get("character_class", "")
        level = character.get("level", 1)
        if char_class in _FULL_CASTERS:
            slots_max = min(5, max(2, level // 2 + 1))
        elif char_class in _HALF_CASTERS:
            slots_max = max(1, level // 3 + 1) if level >= 2 else 0
        else:
            slots_max = 0

        if "spell_slots_remaining" not in character:
            character["spell_slots_remaining"] = slots_max

        stat_key = _SPELL_STAT.get(char_class, "intelligence")
        spell_mod = character.get("stat_modifiers", {}).get(stat_key, 0)
        slots_left = character.get("spell_slots_remaining", slots_max)
        if isinstance(slots_left, dict):
            slots_left = sum(int(v) for v in slots_left.values() if isinstance(v, (int, float)))
        elif not isinstance(slots_left, int):
            slots_left = slots_max
        return {
            "spell_slots_max": slots_max,
            "spell_slots_remaining": slots_left,
            "spell_mod": spell_mod,
            "is_caster": slots_max > 0,
            "can_cast": slots_left > 0 and slots_max > 0,
        }

    def use_spell_slot(self, character: Dict[str, Any]) -> bool:
        info = self.get_spell_info(character)
        if not info["can_cast"]:
            return False
        character["spell_slots_remaining"] = info["spell_slots_remaining"] - 1
        return True

    def restore_spell_slots(self, character: Dict[str, Any], full: bool = True) -> None:
        info = self.get_spell_info(character)
        if full:
            character["spell_slots_remaining"] = info["spell_slots_max"]
        else:
            restored = max(1, info["spell_slots_max"] // 2)
            character["spell_slots_remaining"] = min(
                info["spell_slots_max"],
                character.get("spell_slots_remaining", 0) + restored,
            )
