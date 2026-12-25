"""Declarative RuleSet engine — play any RPG ruleset or invent your own.

The server owns every die roll and every number; the DM LLM reads ``format_rules_for_prompt``
and narrates the outcome returned by ``roll_check``.
"""

from __future__ import annotations

import random
from typing import Any, Literal

from pydantic import BaseModel, Field


class AttributeDef(BaseModel):
    key: str
    label: str
    description: str = ""


class MeterDef(BaseModel):
    key: str
    label: str
    max_value: int = 100
    default_value: int = 100


class VoiceProfile(BaseModel):
    prose_style: str = "vivid, concise, and grounded"
    pacing: str = "brisk — move the scene forward every turn and end on a hook or choice"
    content_boundaries: list[str] = Field(default_factory=list)
    dm_voice_model: str = ""  # Optional OpenRouter/LLM model override for this world/story
    dm_tts_model: str = ""  # Optional ElevenLabs TTS model override (e.g. eleven_flash_v2_5, eleven_multilingual_v2)
    dm_voice_id: str = ""
    dm_voice_settings: dict[str, float] = Field(
        default_factory=lambda: {"stability": 0.48, "similarity_boost": 0.78, "style": 0.30}
    )


class RestRules(BaseModel):
    short_rest_hours: int = 1
    long_rest_hours: int = 8
    short_rest_heal_pct: int = 25
    long_rest_heal_pct: int = 100


class RuleSet(BaseModel):
    id: str
    name: str
    genre: str = "fantasy"
    description: str = ""
    core_roll: Literal["d20", "2d6", "d100", "diceless"] = "d20"
    combat_style: Literal["tactical", "theater", "clock"] = "theater"
    failure_mode: Literal["fail_forward", "strict", "story_first"] = "fail_forward"
    stakes: Literal["death_saves", "scars", "capture", "plot_armor"] = "scars"
    difficulty_bands: dict[str, int] = Field(
        default_factory=lambda: {"easy": 10, "medium": 13, "hard": 16, "deadly": 19}
    )
    attributes: list[AttributeDef] = Field(
        default_factory=lambda: [
            AttributeDef(key="STR", label="Strength", description="Might, force, athletics"),
            AttributeDef(key="DEX", label="Dexterity", description="Agility, stealth, finesse"),
            AttributeDef(key="CON", label="Constitution", description="Grit, endurance, toughness"),
            AttributeDef(key="INT", label="Intelligence", description="Logic, lore, investigation"),
            AttributeDef(key="WIS", label="Wisdom", description="Perception, instinct, willpower"),
            AttributeDef(key="CHA", label="Charisma", description="Presence, persuasion, deception"),
        ]
    )
    meters: list[MeterDef] = Field(
        default_factory=lambda: [
            MeterDef(key="hp", label="HP", max_value=20, default_value=20),
        ]
    )
    rest_rules: RestRules = Field(default_factory=RestRules)
    house_rules: list[str] = Field(default_factory=list)
    voice: VoiceProfile = Field(default_factory=VoiceProfile)


class RollOutcome(BaseModel):
    system: str
    rolls: list[int]
    modifier: int
    total: int
    target: int | None = None
    outcome: Literal[
        "critical_success",
        "success",
        "partial",
        "failure",
        "critical_failure",
        "narrative",
    ]
    summary: str


def roll_check(
    ruleset: RuleSet,
    *,
    modifier: int = 0,
    dc: int | None = None,
    advantage: Literal["advantage", "disadvantage"] | None = None,
    rng: random.Random | None = None,
) -> RollOutcome:
    """Server-side check resolver that honors the campaign's active ``RuleSet``."""
    r = rng or random.Random()
    system = ruleset.core_roll

    if system == "diceless":
        return RollOutcome(
            system="diceless",
            rolls=[],
            modifier=modifier,
            total=modifier,
            target=dc,
            outcome="narrative",
            summary="Diceless resolution — adjudicate purely from fiction, perks, and stakes.",
        )

    if system == "2d6":
        a, b = r.randint(1, 6), r.randint(1, 6)
        rolls = [a, b]
        total = a + b + modifier
        if total >= 10:
            outcome = "critical_success" if a == 6 and b == 6 else "success"
        elif total >= 7:
            outcome = "partial"
        else:
            outcome = "critical_failure" if a == 1 and b == 1 else "failure"
        return RollOutcome(
            system="2d6",
            rolls=rolls,
            modifier=modifier,
            total=total,
            target=10,
            outcome=outcome,
            summary=f"2d6 ({a}+{b}) {modifier:+d} = {total} -> {outcome.replace('_', ' ')}",
        )

    if system == "d100":
        raw = r.randint(1, 100)
        target = dc if dc is not None else 50 + modifier * 5
        if raw <= 5:
            outcome = "critical_success"
        elif raw >= 96:
            outcome = "critical_failure"
        elif raw <= target:
            outcome = "success"
        else:
            outcome = "failure"
        return RollOutcome(
            system="d100",
            rolls=[raw],
            modifier=modifier,
            total=raw,
            target=target,
            outcome=outcome,
            summary=f"d100 rolled {raw} vs target {target} -> {outcome.replace('_', ' ')}",
        )

    # Default: d20
    first = r.randint(1, 20)
    rolls = [first]
    chosen = first
    if advantage in ("advantage", "disadvantage"):
        second = r.randint(1, 20)
        rolls.append(second)
        chosen = max(first, second) if advantage == "advantage" else min(first, second)
    target = dc if dc is not None else ruleset.difficulty_bands.get("medium", 13)
    total = chosen + modifier
    if chosen == 20:
        outcome = "critical_success"
    elif chosen == 1:
        outcome = "critical_failure"
    elif total >= target:
        outcome = "success"
    elif ruleset.failure_mode == "fail_forward" and total >= target - 2:
        outcome = "partial"
    else:
        outcome = "failure"
    return RollOutcome(
        system="d20",
        rolls=rolls,
        modifier=modifier,
        total=total,
        target=target,
        outcome=outcome,
        summary=f"d20 ({'/'.join(map(str, rolls))}) {modifier:+d} = {total} vs DC {target} -> {outcome.replace('_', ' ')}",
    )


def apply_rule_patch(ruleset: RuleSet, patch: dict[str, Any]) -> RuleSet:
    """Validate and merge a partial JSON patch into a ``RuleSet``."""
    data = ruleset.model_dump()
    for key, val in (patch or {}).items():
        if key not in data:
            continue
        if key in ("voice", "rest_rules", "difficulty_bands") and isinstance(val, dict) and isinstance(data[key], dict):
            merged = dict(data[key])
            merged.update(val)
            data[key] = merged
        elif key == "add_house_rules" and isinstance(val, list):
            continue
        else:
            data[key] = val

    # Convenience support for incremental house-rule edits from natural language.
    if isinstance(patch.get("add_house_rules"), list):
        existing = list(data.get("house_rules", []))
        for rule in patch["add_house_rules"]:
            text = str(rule).strip()
            if text and text not in existing:
                existing.append(text)
        data["house_rules"] = existing
    if isinstance(patch.get("remove_house_rules"), list):
        remove_set = {str(r).strip().lower() for r in patch["remove_house_rules"]}
        data["house_rules"] = [r for r in data.get("house_rules", []) if r.strip().lower() not in remove_set]

    return RuleSet.model_validate(data)


def format_rules_for_prompt(ruleset: RuleSet) -> str:
    """Render a compact, authoritative rules block for the DM system prompt."""
    lines = [
        f"Active RuleSet: {ruleset.name} ({ruleset.genre})",
        f"Core Resolution: {ruleset.core_roll} | Combat: {ruleset.combat_style} | Failure: {ruleset.failure_mode} | Stakes: {ruleset.stakes}",
        f"Stats: {', '.join(f'{a.key} ({a.label})' for a in ruleset.attributes)}",
        f"Meters: {', '.join(f'{m.label} (max {m.max_value})' for m in ruleset.meters)}",
        f"DM Voice Style: {ruleset.voice.prose_style}",
        f"Pacing: {ruleset.voice.pacing}",
    ]
    if ruleset.voice.content_boundaries:
        lines.append(f"Content Boundaries: {', '.join(ruleset.voice.content_boundaries)}")
    if ruleset.house_rules:
        lines.append("House Rules (MUST obey):")
        for hr in ruleset.house_rules:
            lines.append(f"- {hr}")
    if ruleset.failure_mode == "fail_forward":
        lines.append("On failure, NEVER stall the scene — always introduce a cost, complication, or hard choice.")
    return "\n".join(lines)


PRESET_RULESETS: dict[str, RuleSet] = {
    "dnd_5e_lite": RuleSet(
        id="dnd_5e_lite",
        name="D&D 5e-Lite",
        genre="heroic fantasy",
        description="Classic d20 + modifier vs DC with heroic pacing and fail-forward near-misses.",
        core_roll="d20",
        combat_style="tactical",
        failure_mode="fail_forward",
        stakes="death_saves",
    ),
    "narrative_pbta": RuleSet(
        id="narrative_pbta",
        name="Narrative (2d6 Story-First)",
        genre="any",
        description="Fast 2d6 resolution: 10+ full hit, 7–9 success with a cost, 6- hard twist.",
        core_roll="2d6",
        combat_style="theater",
        failure_mode="fail_forward",
        stakes="scars",
        house_rules=[
            "Keep rolls rare and dramatic — only roll when failure is genuinely interesting.",
            "7–9 ALWAYS gives the player what they want with a real complication or trade-off.",
        ],
        voice=VoiceProfile(
            prose_style="cinematic, punchy, character-focused",
            pacing="high momentum — cut filler and push straight into the next dilemma",
        ),
    ),
    "gritty_survival": RuleSet(
        id="gritty_survival",
        name="Gritty Survival",
        genre="dark fantasy / post-apoc",
        description="Harsher DCs, tracked stamina and supply, lasting scars, real danger.",
        core_roll="d20",
        combat_style="tactical",
        failure_mode="strict",
        stakes="scars",
        difficulty_bands={"easy": 12, "medium": 15, "hard": 18, "deadly": 21},
        meters=[
            MeterDef(key="hp", label="HP", max_value=16, default_value=16),
            MeterDef(key="stamina", label="Stamina", max_value=10, default_value=10),
            MeterDef(key="supply", label="Supply", max_value=6, default_value=6),
        ],
        house_rules=[
            "Exhaustion, weather, and light matter in every scene.",
            "Healing is slow; fleeing and clever prep beat fair fights.",
        ],
        voice=VoiceProfile(
            prose_style="spare, tactile, atmospheric, unsentimental",
            pacing="tense and deliberate — every resource spent feels weighty",
        ),
    ),
    "mystery_horror": RuleSet(
        id="mystery_horror",
        name="Investigation & Dread",
        genre="mystery / cosmic horror",
        description="d100 roll-under checks, Sanity meter, and ticking danger clocks.",
        core_roll="d100",
        combat_style="clock",
        failure_mode="fail_forward",
        stakes="scars",
        meters=[
            MeterDef(key="hp", label="Health", max_value=12, default_value=12),
            MeterDef(key="sanity", label="Sanity", max_value=100, default_value=100),
        ],
        house_rules=[
            "Clues are never locked behind a single failed roll — failure costs time, safety, or sanity.",
        ],
        voice=VoiceProfile(
            prose_style="moody, observant, quietly unsettling",
            pacing="slow-burn dread with sharp reveals",
        ),
    ),
    "freeform": RuleSet(
        id="freeform",
        name="Freeform Story",
        genre="any",
        description="Diceless collaborative storytelling guided by perks, relationships, and choices.",
        core_roll="diceless",
        combat_style="theater",
        failure_mode="story_first",
        stakes="plot_armor",
        house_rules=[
            "Never ask for dice rolls. Honor the character's perks, flaws, and clever plans.",
        ],
    ),
}


def get_preset_ruleset(preset_id: str) -> RuleSet:
    if preset_id in PRESET_RULESETS:
        return PRESET_RULESETS[preset_id].model_copy(deep=True)
    return PRESET_RULESETS["dnd_5e_lite"].model_copy(deep=True)
