"""Focused tests for Decision-gated clock ticks, story shift, and location detection."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.campaign_state import DynamicClock
from core.dm_pipeline_v2 import DMPipelineV2


class _StubRouter:
    async def generate_text(self, *_args, **_kwargs) -> str:
        return ""


class _StubDecision:
    async def decide(self, prompt: str, *, kind: str = "choice", options=None):
        if "meaningful story shift" in prompt:
            return {"answer": True}
        if "Spring Tide" in prompt:
            return {"answer": True}
        if "Rival Guild" in prompt:
            return {"answer": False}
        if "physically arrive at a different named location" in prompt:
            return {"answer": True}
        if "Which known location" in prompt:
            return {"choice": "Old Lighthouse"}
        if "genuinely trigger one of those surprises" in prompt:
            return {"answer": True}
        if "How severe should physical harm" in prompt:
            return {"choice": "lethal"}
        if "attitude/trust toward the player shift" in prompt:
            return {"choice": "colder"}
        if "tactical advantage" in prompt:
            return {"choice": "advantage"}
        if "response shape fits" in prompt:
            return {"choice": "conversation"}
        if "distinct voice/attitude" in prompt:
            return {"choice": "sarcastic"}
        if "repeating the same scene/tension" in prompt:
            return {"answer": True}
        if options:
            return {"choice": options[0]}
        return {"answer": False}


@pytest.mark.asyncio
async def test_decision_gates_story_shift_clocks_and_location() -> None:
    pipeline = DMPipelineV2(llm_router=_StubRouter(), decision_client=_StubDecision())

    assessment = await pipeline.assess_turn("I break the seal and reveal the spy.", genre="mystery")
    assert assessment["story_shifted"] is True

    clocks = [
        DynamicClock(id="CLK-1", label="Spring Tide", segments=4),
        DynamicClock(id="CLK-2", label="Rival Guild", segments=6),
    ]
    ticked = await pipeline.evaluate_clock_ticks(
        clocks,
        player_input="I wait until midnight.",
        dm_reply="The water climbs higher up the dock steps.",
    )
    assert ticked == ["CLK-1"]

    new_loc = await pipeline.detect_location_change(
        player_input="I row across to the lighthouse.",
        dm_reply="You step onto the slick rocks beneath the Old Lighthouse.",
        current_location="Saltmere",
        known_locations=["Saltmere", "Old Lighthouse", "Sunken Vault"],
    )
    assert new_loc == "Old Lighthouse"

    interrupt = await pipeline.check_earned_interrupt(
        player_input="I step onto the loose flagstone by the altar.",
        planned_beats=["Altar trap triggers when stepped on"],
        secret_twists=["The priest is already watching"],
    )
    assert interrupt is True
    assert assessment["advantage"] == "advantage"

    sev = await pipeline.assess_damage_severity(
        player_input="I dive straight into the dragon's fire.",
        intent="combat",
    )
    assert sev == "lethal"

    shift = await pipeline.assess_npc_reaction(
        target_name="Elara",
        player_input="I lie to her about the lantern.",
        dm_reply="Her eyes narrow coldly.",
    )
    assert shift == "colder"
    assert assessment["reply_mode"] == "conversation"

    vibe = await pipeline.pick_npc_voice(player_input="I ask the guard for directions.", location="Gate")
    assert vibe == "sarcastic"

    stalling = await pipeline.check_is_stalling(
        prev_dm_reply="The bell hums and the water rises.",
        latest_dm_reply="The bell hums again and the water keeps rising.",
    )
    assert stalling is True
