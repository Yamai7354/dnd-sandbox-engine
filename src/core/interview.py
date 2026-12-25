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

CHOICE_LIBRARY = {
    "concept": [
        {
            "label": "Oathbound Champion",
            "summary": "A visible hero who steps forward when everyone else hesitates.",
            "pros": ["Easy party anchor", "Strong moral clarity", "Great for bold scenes"],
            "cons": ["Enemies notice you first", "Secrets are harder to keep"],
            "hook": "Someone will eventually test what your oath is worth.",
            "answer": "An oathbound champion: brave, visible, protective, and haunted by the cost of keeping promises.",
        },
        {
            "label": "Clever Knife",
            "summary": "A charming problem-solver who wins with nerve, secrets, and timing.",
            "pros": ["Excellent in intrigue", "Flexible in danger", "Strong social play"],
            "cons": ["Trust can be fragile", "Plans may backfire loudly"],
            "hook": "You know a secret that powerful people would kill to bury.",
            "answer": "A clever knife: charming, slippery, daring, and always one secret ahead of trouble.",
        },
        {
            "label": "Wild-Touched Mystic",
            "summary": "A strange wanderer tied to old magic, omens, spirits, or forbidden stars.",
            "pros": ["Memorable presence", "Great mystery hooks", "Strong magic identity"],
            "cons": ["Normal society may distrust you", "Power comes with weird obligations"],
            "hook": "The source of your power wants something back.",
            "answer": "A wild-touched mystic: uncanny, instinctive, magical, and bound to a force that is not finished with them.",
        },
    ],
    "race": [
        {
            "label": "Human",
            "summary": "Ambitious, adaptable, and easy to tie into any faction or homeland.",
            "pros": ["Fits any class", "Grounded roleplay", "Many social doors open"],
            "cons": ["Less naturally exotic", "Needs a sharper personal angle"],
            "hook": "Your ordinary name is attached to an extraordinary rumor.",
            "answer": "Human, with ambition and a personal reputation that is starting to outrun them.",
        },
        {
            "label": "Elf",
            "summary": "Graceful, long-lived, and carrying old memories into present trouble.",
            "pros": ["Strong magic/stealth flavor", "Ancient ties", "Elegant social contrast"],
            "cons": ["Old grudges follow you", "You may feel distant from shorter-lived allies"],
            "hook": "You recognize a symbol everyone else thinks is forgotten.",
            "answer": "Elf, shaped by old history, keen senses, and a memory that makes the current crisis personal.",
        },
        {
            "label": "Tiefling",
            "summary": "Marked by infernal legacy, impossible to ignore, and built for dramatic entrances.",
            "pros": ["Instant visual identity", "Great outsider story", "Strong charisma angle"],
            "cons": ["Prejudice follows you", "Your bloodline invites assumptions"],
            "hook": "A fiendish name from your lineage has started appearing in fresh contracts.",
            "answer": "Tiefling, magnetic and mistrusted, with an infernal legacy they intend to define on their own terms.",
        },
    ],
    "character_class": [
        {
            "label": "Fighter",
            "summary": "A disciplined weapon master who turns pressure into decisive action.",
            "pros": ["Reliable in combat", "Easy to learn", "Looks heroic fast"],
            "cons": ["Needs roleplay spice outside combat", "Problems can tempt a direct solution"],
            "hook": "Your signature fighting style is recognized by an old enemy.",
            "answer": "Fighter, a decisive weapon master whose training carries a recognizable history.",
        },
        {
            "label": "Rogue",
            "summary": "A precise operator who finds the weak point in locks, lies, and monsters.",
            "pros": ["Great skills", "Excellent scouting", "Big dramatic turns"],
            "cons": ["Fragile if cornered", "Suspicion comes naturally"],
            "hook": "You stole something small that points to something enormous.",
            "answer": "Rogue, a precise and daring operator who survives by finding the weak point first.",
        },
        {
            "label": "Wizard",
            "summary": "A scholar of dangerous truths who can reshape the battlefield with preparation.",
            "pros": ["Huge magic variety", "Great lore hooks", "Power grows dramatically"],
            "cons": ["Vulnerable early", "Preparation matters"],
            "hook": "Your spellbook contains a page that writes back.",
            "answer": "Wizard, a dangerous scholar with a spellbook full of answers that create new problems.",
        },
    ],
    "stats": [
        {
            "label": "Powerhouse",
            "summary": "Win by hitting hard, standing firm, and making danger regret choosing you.",
            "pros": ["Strong combat identity", "High physical confidence", "Clear spotlight moments"],
            "cons": ["Subtle problems may be trickier", "Magic and intrigue can expose gaps"],
            "hook": "Your strength once saved someone, or ruined everything.",
            "answer": "They should excel at strength, endurance, and direct combat pressure.",
        },
        {
            "label": "Shadow Specialist",
            "summary": "Win by moving first, vanishing fast, and turning the environment into a weapon.",
            "pros": ["Great stealth", "Strong exploration", "Creative problem solving"],
            "cons": ["Can struggle when trapped", "Team plans need coordination"],
            "hook": "You can enter one place in the world that no one else can.",
            "answer": "They should excel at stealth, agility, scouting, and precise timing.",
        },
        {
            "label": "Silver Tongue",
            "summary": "Win by reading people, shifting rooms, and making enemies hesitate.",
            "pros": ["Powerful social play", "Great leadership", "Opens non-combat routes"],
            "cons": ["Not every monster negotiates", "Lies can become future debts"],
            "hook": "Someone believed your lie so completely it became your problem.",
            "answer": "They should excel at charisma, persuasion, deception, and reading people.",
        },
    ],
    "backstory": [
        {
            "label": "Last Survivor",
            "summary": "You carry the memory of a fallen crew, village, order, or family.",
            "pros": ["Immediate emotional drive", "Clear enemies/allies", "Strong heroic stakes"],
            "cons": ["Heavy past", "Revenge can narrow choices"],
            "hook": "One person from that disaster may still be alive.",
            "answer": "They were shaped by surviving a disaster that took people they loved, and they still need answers.",
        },
        {
            "label": "Disgraced Insider",
            "summary": "You once belonged to power, then lost your place, title, or protection.",
            "pros": ["Built-in intrigue", "Useful contacts", "Personal redemption arc"],
            "cons": ["Old rivals know your habits", "Your name can close doors"],
            "hook": "The people who cast you out now need your help.",
            "answer": "They came from an influential circle but were disgraced, exiled, or blamed for something unresolved.",
        },
        {
            "label": "Debt-Bound Wanderer",
            "summary": "You owe a life, a fortune, a favor, or a promise that keeps catching up.",
            "pros": ["Flexible motivation", "Easy quest hooks", "Great moral pressure"],
            "cons": ["Obligations interrupt plans", "Patrons may demand ugly favors"],
            "hook": "The debt holder just changed the terms.",
            "answer": "They are a wanderer carrying a dangerous debt, promise, or favor that cannot be ignored forever.",
        },
    ],
    "alignment": [
        {
            "label": "Principled Mercy",
            "summary": "You believe people can be better, but you are not naive about the cost.",
            "pros": ["Strong party trust", "Heroic choices feel meaningful", "Good NPC bonds"],
            "cons": ["Mercy can be exploited", "Hard calls hurt more"],
            "hook": "You once spared someone who became dangerous.",
            "answer": "They lean good: merciful and principled, but willing to make hard calls when lives are on the line.",
        },
        {
            "label": "Necessary Chaos",
            "summary": "You break bad systems, ignore rotten rules, and improvise under fire.",
            "pros": ["Exciting choices", "Strong rebel energy", "Great for heists and rescues"],
            "cons": ["Authorities become recurring problems", "Plans can become messy"],
            "hook": "A law you broke saved lives, and someone powerful hates that.",
            "answer": "They lean chaotic good or chaotic neutral: suspicious of authority, loyal to people over rules.",
        },
        {
            "label": "Cold Ledger",
            "summary": "You track debts, outcomes, and survival before sentiment.",
            "pros": ["Sharp moral tension", "Useful pragmatism", "Great antihero edge"],
            "cons": ["Trust must be earned", "Compassion may arrive late"],
            "hook": "One old calculation still keeps you awake.",
            "answer": "They are pragmatic and morally grey, judging choices by cost, leverage, and survival.",
        },
    ],
    "equipment": [
        {
            "label": "Battle-Scarred Kit",
            "summary": "Weapons, armor, and practical tools that say you have survived real danger.",
            "pros": ["Combat-ready", "Visually grounded", "Easy to justify in scenes"],
            "cons": ["Less subtle", "Gear marks you as trouble"],
            "hook": "One item bears the mark of a battle you never talk about.",
            "answer": "Battle-worn weapons, practical armor, and one marked item from a fight they survived.",
        },
        {
            "label": "Thief's Little Miracles",
            "summary": "Lockpicks, hidden blades, disguises, and small objects with big consequences.",
            "pros": ["Great utility", "Fun creative options", "Strong intrigue flavor"],
            "cons": ["Suspicious if found", "Not built for a fair fight"],
            "hook": "A stolen trinket is more important than it looks.",
            "answer": "Lockpicks, a concealed weapon, disguises or tools, and one stolen object with hidden importance.",
        },
        {
            "label": "Arcane Relic",
            "summary": "A focus, charm, book, or heirloom that makes your magic feel personal.",
            "pros": ["Strong signature image", "Great mystery", "Easy spell flavor"],
            "cons": ["May attract magical attention", "Losing it would hurt"],
            "hook": "The relic sometimes reacts before danger appears.",
            "answer": "An arcane focus or heirloom, travel gear, and a relic that seems to know more than it should.",
        },
    ],
    "hooks": [
        {
            "label": "Beloved in Danger",
            "summary": "Someone matters enough that their safety can change your plans.",
            "pros": ["Immediate emotional stakes", "Clear heroic drive", "Great recurring NPC"],
            "cons": ["Enemies can pressure you", "Rescue choices may conflict with party goals"],
            "hook": "They sent a message that sounds wrong in a way only you notice.",
            "answer": "They care about someone vulnerable or missing, and that person may be in danger now.",
        },
        {
            "label": "Unfinished Rivalry",
            "summary": "Someone beat, betrayed, exposed, or escaped you, and the score is not settled.",
            "pros": ["Built-in antagonist", "Personal tension", "Easy dramatic reveals"],
            "cons": ["Pride can cloud judgment", "The rival knows how to bait you"],
            "hook": "Your rival has started using your name.",
            "answer": "They have unfinished business with a rival who knows exactly how to hurt their pride.",
        },
        {
            "label": "Forbidden Promise",
            "summary": "You swore to do something dangerous, secret, or morally complicated.",
            "pros": ["Strong campaign direction", "Great dilemmas", "Makes choices consequential"],
            "cons": ["The promise may cost you", "Keeping it secret creates pressure"],
            "hook": "The promise comes due sooner than expected.",
            "answer": "They are bound by a forbidden promise that could protect someone or destroy their reputation.",
        },
    ],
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
        "choices": _get_choices("concept", {}),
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
        "choices": _get_choices(next_step, session["answers"]),
        "progress": f"{progress_num}/{len(INTERVIEW_STEPS)}",
        "complete": False,
    }


def _get_choices(step: str, answers: Dict[str, str]) -> List[Dict[str, Any]]:
    """Return curated choice cards for the current interview step."""
    choices = CHOICE_LIBRARY.get(step, [])
    return [dict(choice) for choice in choices]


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


def _build_signature_perk(answers: Dict[str, str], data: Dict[str, Any]) -> Dict[str, str]:
    """Create one distinctive play hook from the interview answers."""
    character_class = data.get("character_class") or answers.get("character_class") or "Adventurer"
    concept = answers.get("concept", "a dangerous reputation")
    hooks = answers.get("hooks", "unfinished business")

    class_hooks = {
        "Fighter": ("Opening Stance", "Once per scene, name the fighting lesson this moment reminds you of to spot the cleanest way into danger."),
        "Wizard": ("Marginalia That Moves", "Your notes occasionally rearrange into a clue about magic, history, or a hidden pattern nearby."),
        "Rogue": ("Trouble's Favorite Key", "When a lock, lie, or escape route matters, you can identify the riskiest shortcut before anyone else sees it."),
        "Cleric": ("Answered Under Breath", "A quiet prayer can reveal who is hurting most in a tense room."),
        "Paladin": ("Oath on the Air", "When you state a promise aloud, honest witnesses can feel whether you mean it."),
        "Ranger": ("Known by the Trail", "Tracks, weather, and local rumors point you toward the creature or person most out of place."),
        "Bard": ("Room-Turning Line", "Once per scene, a perfectly timed phrase can shift an audience from hostile to curious."),
        "Druid": ("Wild Omen", "Small natural signs warn you when a place has been poisoned, cursed, or spiritually disturbed."),
        "Barbarian": ("Scarred Warning", "An old scar aches when someone nearby is about to choose violence."),
        "Sorcerer": ("Bloodline Flare", "Your magic leaves a signature sign that can intimidate, inspire, or reveal your heritage."),
        "Warlock": ("Patron's Tell", "Your patron marks people who are useful, doomed, or lying, though never for free."),
        "Monk": ("Still Point", "In chaos, you can find the one person or object everything is turning around."),
    }
    name, description = class_hooks.get(character_class, (
        "Legend in the Making",
        "Once per session, your reputation creates a useful complication before you even enter the room.",
    ))

    return {
        "name": name,
        "description": description,
        "story_trigger": f"Tie it to {concept} and pressure it through {hooks}.",
    }


def _ensure_signature_fields(answers: Dict[str, str], data: Dict[str, Any]) -> None:
    perk = data.get("signature_perk")
    if not isinstance(perk, dict) or not perk.get("name") or not perk.get("description"):
        data["signature_perk"] = _build_signature_perk(answers, data)

    if not data.get("signature_hook"):
        data["signature_hook"] = data["signature_perk"].get("story_trigger", "")


def _infer_character_class(raw_value: str) -> str:
    for class_name in _CLASS_STAT_SEEDS:
        if class_name.lower() in (raw_value or "").lower():
            return class_name
    return raw_value or "Fighter"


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
- "signature_perk": object with "name", "description", and "story_trigger"; make it a distinctive level-1 narrative perk that follows from their class, concept, and hooks
- "signature_hook": one punchy sentence explaining how the DM should pressure or spotlight that perk in play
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
        char_class = _infer_character_class(data.get("character_class", "Fighter"))
        data["character_class"] = char_class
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
        _ensure_signature_fields(answers, data)

        return data

    except Exception as e:
        print(f"Interview finalization error: {e}")
        char_class = _infer_character_class(answers.get("character_class", "Fighter"))
        base_stats = dict(_CLASS_STAT_SEEDS.get(char_class, _DEFAULT_STATS))
        data = {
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
        _ensure_signature_fields(answers, data)
        return data


def get_session(session_id: str) -> Optional[Dict[str, Any]]:
    return _sessions.get(session_id)
