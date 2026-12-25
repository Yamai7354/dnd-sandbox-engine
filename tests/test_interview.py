import pytest

from src.core import interview


class FakeLLM:
    def __init__(self):
        self.prompts = []

    async def generate_text(self, prompt, task_type="story", system_prompt=None):
        self.prompts.append(prompt)
        return """{
            "name": "Veyra Flint",
            "race": "Tiefling",
            "character_class": "Rogue",
            "level": 1,
            "alignment": "Chaotic Good",
            "backstory": "Veyra stole from a corrupt counting house and now hunts the ledger that can clear her sister's name.",
            "traits": ["magnetic under pressure", "never leaves a locked door alone"],
            "bonds": ["her sister Mara"],
            "flaws": ["trusts a daring plan more than a safe one"],
            "starting_equipment": ["silvered dagger", "lockpicks", "blackmail ledger"],
            "ally": "Mara Flint",
            "rival": "Magister Odran"
        }"""


class FailingLLM:
    async def generate_text(self, prompt, task_type="story", system_prompt=None):
        raise RuntimeError("offline")


def test_start_session_returns_exciting_choice_cards_with_tradeoffs():
    session = interview.start_session()

    choices = session["choices"]
    assert len(choices) >= 3
    assert all(choice["label"] for choice in choices)
    assert all(choice["summary"] for choice in choices)
    assert all(choice["pros"] for choice in choices)
    assert all(choice["cons"] for choice in choices)
    assert all(choice["hook"] for choice in choices)


def test_every_interview_step_has_choice_cards_with_tradeoffs():
    for step in interview.INTERVIEW_STEPS:
        choices = interview._get_choices(step, {})
        assert choices, step
        assert all(choice["pros"] and choice["cons"] and choice["hook"] for choice in choices)


@pytest.mark.asyncio
async def test_interview_final_character_has_signature_perk_even_when_llm_omits_it():
    llm = FakeLLM()
    session = interview.start_session()
    session_id = session["session_id"]

    answers = [
        "A silver-tongued rebel who steals secrets.",
        "Tiefling",
        "Rogue",
        "Stealth and persuasion",
        "She crossed a corrupt counting house.",
        "Chaotic Good",
        "Lockpicks, dagger, and a stolen ledger",
        "Her sister Mara; Magister Odran wants the ledger back.",
    ]

    result = None
    for answer in answers:
        result = await interview.process_answer(session_id, answer, llm)

    character = result["character"]
    assert character["signature_perk"]["name"]
    assert character["signature_perk"]["description"]
    assert character["signature_hook"]
    assert "signature_perk" in llm.prompts[-1]


@pytest.mark.asyncio
async def test_interview_fallback_infers_class_from_descriptive_choice_answer():
    session = interview.start_session()
    session_id = session["session_id"]

    answers = [
        "A clever knife who steals secrets.",
        "Tiefling",
        "Rogue, a precise and daring operator who survives by finding the weak point first.",
        "Stealth and persuasion",
        "She crossed a corrupt counting house.",
        "Chaotic Good",
        "Lockpicks, dagger, and a stolen ledger",
        "Her sister Mara; Magister Odran wants the ledger back.",
    ]

    result = None
    for answer in answers:
        result = await interview.process_answer(session_id, answer, FailingLLM())

    character = result["character"]
    assert character["character_class"] == "Rogue"
    assert character["stats"]["dexterity"] == 17
    assert character["signature_perk"]["name"] == "Trouble's Favorite Key"
