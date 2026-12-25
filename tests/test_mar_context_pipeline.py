import pytest

from src.core.dm_pipeline_v2 import DMPipelineV2
from src.core.ruleset import get_preset_ruleset, roll_check


@pytest.mark.asyncio
async def test_mar_context_pipeline_assembles_ordered_fragments():
    pipeline = DMPipelineV2(llm_router=None)
    rs = get_preset_ruleset("narrative_pbta")
    outcome = roll_check(rs, modifier=2)

    prompt = await pipeline.assemble_user_prompt(
        state_snapshot="Character: Mara — HP 14/14",
        recalled_snippets=["The ferryman owes Mara a favor."],
        history_text="user: I hail the boat.",
        player_input="I step aboard quietly.",
        intent="investigate",
        roll_outcome=outcome,
    )

    state_idx = prompt.index("### LIVE CAMPAIGN STATE")
    mem_idx = prompt.index("### RELEVANT MEMORY & LORE")
    hist_idx = prompt.index("### RECENT EXCHANGES")
    turn_idx = prompt.index("### PLAYER INTENT (hint): investigate")
    assert state_idx < mem_idx < hist_idx < turn_idx
    assert outcome.summary in prompt
    assert "The ferryman owes Mara a favor." in prompt
    assert "I step aboard quietly." in prompt
