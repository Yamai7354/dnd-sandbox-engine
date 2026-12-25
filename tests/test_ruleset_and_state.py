import random

from src.core.campaign_state import DynamicClock, build_unified_snapshot
from src.core.ruleset import (
    PRESET_RULESETS,
    apply_rule_patch,
    format_rules_for_prompt,
    get_preset_ruleset,
    roll_check,
)


def test_roll_check_covers_all_core_systems():
    rng = random.Random(42)

    d20 = roll_check(get_preset_ruleset("dnd_5e_lite"), modifier=3, dc=13, rng=rng)
    assert d20.system == "d20"
    assert d20.total == d20.rolls[0] + 3

    pbta = roll_check(get_preset_ruleset("narrative_pbta"), modifier=2, rng=rng)
    assert pbta.system == "2d6"
    assert len(pbta.rolls) == 2
    assert pbta.outcome in ("critical_success", "success", "partial", "failure", "critical_failure")

    d100 = roll_check(get_preset_ruleset("mystery_horror"), dc=55, rng=rng)
    assert d100.system == "d100"
    assert 1 <= d100.rolls[0] <= 100

    diceless = roll_check(get_preset_ruleset("freeform"), modifier=0, rng=rng)
    assert diceless.outcome == "narrative"
    assert diceless.rolls == []


def test_apply_rule_patch_preserves_nested_fields_and_updates_house_rules():
    rs = PRESET_RULESETS["dnd_5e_lite"].model_copy(deep=True)
    patched = apply_rule_patch(
        rs,
        {
            "voice": {"prose_style": "gritty noir"},
            "add_house_rules": ["No resurrection magic."],
        },
    )
    assert patched.voice.prose_style == "gritty noir"
    assert patched.voice.pacing == rs.voice.pacing
    assert "No resurrection magic." in patched.house_rules
    assert "No resurrection magic." in format_rules_for_prompt(patched)


def test_clock_triggers_only_once_on_completion():
    clock = DynamicClock(label="Guard Patrol", segments=2, consequence="Alarms ring")
    assert clock.tick(1) is False
    assert clock.tick(1) is True
    assert clock.completed is True
    assert clock.tick(1) is False


def test_unified_snapshot_includes_perk_clocks_and_mechanics():
    snap = build_unified_snapshot(
        character={
            "name": "Kael",
            "race": "Human",
            "character_class": "Ranger",
            "level": 2,
            "hp": 14,
            "max_hp": 18,
            "ac": 14,
            "signature_perk": {"name": "Iron Compass", "description": "Always senses north."},
        },
        clocks=[DynamicClock(label="Storm Front", segments=4, filled=2)],
        mechanic_events=[{"title": "Roll", "summary": "d20 +3 = 17 vs DC 13"}],
        player_id="player_2",
    )
    assert "player_2" in snap
    assert "Iron Compass" in snap
    assert "Storm Front (2/4" in snap
    assert "d20 +3 = 17" in snap
