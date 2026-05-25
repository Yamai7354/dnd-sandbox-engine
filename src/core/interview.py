"""
Phase 7 — Character Interview Engine (CG-1, CG-2, CG-3)
Guides the player step-by-step through character creation via a conversational flow.
Each answer adapts the next question. At the end, CharacterGenerator is called.
"""
import uuid
import json
from typing import Dict, Any, Optional, List
from .llm_client import ModelRouter

# Step definitions — order matters
INTERVIEW_STEPS = [
    "concept",
    "race",
    "character_class",
    "stats",
    "backstory",
    "alignment",
    "equipment",
    "hooks",
]

STEP_PROMPTS = {
    "concept": "What kind of character do you want to play? Describe the vibe — heroic, cunning, mysterious, chaotic, etc. Any inspiration or archetype in mind?",
    "race": None,       # generated dynamically based on concept
    "character_class": None,  # generated dynamically based on race + concept
    "stats": "What do you want your character to excel at? (e.g., combat strength, stealth, magic, charisma/persuasion, survival)",
    "backstory": "Where did your character come from? What defining event shaped who they are today?",
    "alignment": "How does your character approach moral decisions? Are they lawful, chaotic, good, evil, or somewhere in the grey?",
    "equipment": "What kind of starting gear fits this character? (e.g., heavy weapons, light tools, arcane focus, a stolen artifact)",
    "hooks": "Who does your character care about — and who do they have unfinished business with?",
}

# In-memory session store
_sessions: Dict[str, Dict[str, Any]] = {}


def _make_session(session_id: str) -> Dict[str, Any]:
    return {
        "id": session_id,
        "step_index": 0,
        "answers": {},
        "complete": False,
        "character": None,
    }


def start_session() -> Dict[str, Any]:
    """CG-1: Begin a new character creation interview session."""
    session_id = str(uuid.uuid4())
    _sessions[session_id] = _make_session(session_id)
    return {
        "session_id": session_id,
        "step": INTERVIEW_STEPS[0],
        "question": STEP_PROMPTS["concept"],
        "progress": f"1/{len(INTERVIEW_STEPS)}",
    }


async def process_answer(session_id: str, answer: str, llm: ModelRouter) -> Dict[str, Any]:
    """
    CG-2 / CG-3: Record the player's answer, generate the next adaptive question,
    or finalize the character when all steps are done.
    """
    session = _sessions.get(session_id)
    if not session:
        return {"error": "Session not found. Call /api/interview/start first."}

    if session["complete"]:
        return {"complete": True, "character": session["character"]}

    current_step = INTERVIEW_STEPS[session["step_index"]]
    session["answers"][current_step] = answer
    session["step_index"] += 1

    # All steps answered — generate the character
    if session["step_index"] >= len(INTERVIEW_STEPS):
        character = await _finalize_character(session["answers"], llm)
        session["complete"] = True
        session["character"] = character
        return {"complete": True, "character": character}

    next_step = INTERVIEW_STEPS[session["step_index"]]
    question = await _generate_question(next_step, session["answers"], llm)
    progress_num = session["step_index"] + 1

    return {
        "session_id": session_id,
        "step": next_step,
        "question": question,
        "progress": f"{progress_num}/{len(INTERVIEW_STEPS)}",
        "complete": False,
    }


async def _generate_question(step: str, answers: Dict[str, str], llm: ModelRouter) -> str:
    """CG-2: Adaptively generate the next question based on prior answers."""
    # Static questions don't need LLM
    if STEP_PROMPTS.get(step):
        return STEP_PROMPTS[step]

    # Dynamic questions use LLM for context-awareness
    context_summary = "\n".join([f"- {k}: {v}" for k, v in answers.items()])

    if step == "race":
        prompt = f"""
A player is creating a D&D character. So far they've described their concept as:
{answers.get('concept', 'unknown')}

Ask them what race or species they want to play, and briefly suggest 3-4 options that
fit their concept (e.g., if they want to be sneaky, suggest Elf/Halfling/Tiefling).
Keep it to 2-3 sentences. Be conversational, not clinical.
"""
    elif step == "character_class":
        prompt = f"""
A player is creating a D&D character with these details so far:
{context_summary}

Ask them what class or role they want to fill, and briefly suggest 2-3 classes that
match their concept and chosen race. Keep it to 2-3 sentences. Be conversational.
"""
    else:
        prompt = f"Ask a concise character creation question for the '{step}' aspect based on these answers so far:\n{context_summary}\nOne question only."

    try:
        return await llm.generate_text(
            prompt,
            task_type="story",
            system_prompt="You are a friendly D&D character creation guide. Ask one clear, engaging question."
        )
    except Exception:
        return STEP_PROMPTS.get(step, f"Tell me about your character's {step}.")


def _stat_modifier(score: int) -> int:
    return (score - 10) // 2


# Default stat arrays by class focus
_CLASS_STAT_SEEDS = {
    "Fighter":   {"strength": 16, "dexterity": 13, "constitution": 15, "intelligence": 10, "wisdom": 11, "charisma": 10},
    "Wizard":    {"strength": 8,  "dexterity": 13, "constitution": 12, "intelligence": 17, "wisdom": 14, "charisma": 11},
    "Rogue":     {"strength": 10, "dexterity": 17, "constitution": 13, "intelligence": 13, "wisdom": 11, "charisma": 12},
    "Cleric":    {"strength": 13, "dexterity": 10, "constitution": 14, "intelligence": 11, "wisdom": 17, "charisma": 12},
    "Paladin":   {"strength": 16, "dexterity": 10, "constitution": 14, "intelligence": 9,  "wisdom": 11, "charisma": 15},
    "Ranger":    {"strength": 13, "dexterity": 16, "constitution": 13, "intelligence": 12, "wisdom": 14, "charisma": 9},
    "Bard":      {"strength": 10, "dexterity": 14, "constitution": 12, "intelligence": 13, "wisdom": 11, "charisma": 17},
    "Druid":     {"strength": 10, "dexterity": 12, "constitution": 13, "intelligence": 13, "wisdom": 17, "charisma": 11},
    "Barbarian": {"strength": 17, "dexterity": 13, "constitution": 16, "intelligence": 8,  "wisdom": 10, "charisma": 9},
    "Sorcerer":  {"strength": 8,  "dexterity": 13, "constitution": 12, "intelligence": 13, "wisdom": 10, "charisma": 17},
    "Warlock":   {"strength": 9,  "dexterity": 13, "constitution": 13, "intelligence": 13, "wisdom": 11, "charisma": 17},
    "Monk":      {"strength": 13, "dexterity": 16, "constitution": 13, "intelligence": 11, "wisdom": 15, "charisma": 9},
}
_DEFAULT_STATS = {"strength": 12, "dexterity": 12, "constitution": 12, "intelligence": 12, "wisdom": 12, "charisma": 12}


async def _finalize_character(answers: Dict[str, str], llm: ModelRouter) -> Optional[Dict[str, Any]]:
    """CG-3 / CG-10: Convert all interview answers into a structured character JSON."""
    answers_text = "\n".join([f"- {k}: {v}" for k, v in answers.items()])

    prompt = f"""
A player has answered the following questions to build their D&D character:
{answers_text}

Based on these answers, generate a complete character profile as strictly formatted JSON:
- "name": A fitting name based on their race and backstory
- "race": The chosen race (infer from 'race' answer)
- "character_class": The chosen class (infer from 'character_class' answer) — must be one of: Fighter, Wizard, Rogue, Cleric, Paladin, Ranger, Bard, Druid, Barbarian, Sorcerer, Warlock, Monk
- "level": 1
- "alignment": (infer from 'alignment' answer)
- "backstory": 2-3 sentences synthesized from their backstory and concept answers
- "traits": list of 2 personality traits (from concept + backstory)
- "bonds": list of 1-2 things they care about (from hooks answer)
- "flaws": list of 1 believable flaw
- "starting_equipment": list of 2-3 item names from their equipment answer
- "ally": short string — who they care about from hooks
- "rival": short string — their unfinished business
"""

    try:
        res = await llm.generate_text(
            prompt,
            task_type="story",
            system_prompt="You are a D&D character sheet generator. Return strictly formatted JSON only."
        )
        clean = res.strip().replace("```json", "").replace("```", "")
        data = json.loads(clean)

        # Compute numeric stats from class defaults (IX-2)
        char_class = data.get("character_class", "Fighter")
        base_stats = dict(_CLASS_STAT_SEEDS.get(char_class, _DEFAULT_STATS))
        modifiers = {k: _stat_modifier(v) for k, v in base_stats.items()}

        # Derive HP and AC from stats
        con_mod = modifiers.get("constitution", 0)
        dex_mod = modifiers.get("dexterity", 0)
        hp_map = {"Fighter": 10, "Paladin": 10, "Barbarian": 12, "Cleric": 8, "Druid": 8,
                  "Ranger": 10, "Rogue": 8, "Bard": 8, "Monk": 8, "Wizard": 6,
                  "Sorcerer": 6, "Warlock": 8}
        hit_die = hp_map.get(char_class, 8)
        hp = hit_die + con_mod

        data["stats"] = base_stats
        data["stat_modifiers"] = modifiers
        data["hp"] = max(1, hp)
        data["max_hp"] = max(1, hp)
        data["ac"] = 10 + dex_mod
        data["level"] = 1
        data["xp"] = 0

        return data

    except Exception as e:
        print(f"Interview finalization error: {e}")
        char_class = answers.get("character_class", "Fighter")
        base_stats = dict(_CLASS_STAT_SEEDS.get(char_class, _DEFAULT_STATS))
        return {
            "name": "Unknown Hero",
            "race": answers.get("race", "Human"),
            "character_class": char_class,
            "level": 1,
            "alignment": answers.get("alignment", "True Neutral"),
            "backstory": answers.get("backstory", "Their past is a mystery."),
            "traits": [], "bonds": [], "flaws": [],
            "stats": base_stats,
            "stat_modifiers": {k: _stat_modifier(v) for k, v in base_stats.items()},
            "hp": 8, "max_hp": 8, "ac": 11,
            "starting_equipment": [], "ally": "", "rival": "",
            "xp": 0,
        }


def get_session(session_id: str) -> Optional[Dict[str, Any]]:
    return _sessions.get(session_id)
