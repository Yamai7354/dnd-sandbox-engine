"""Verify concise narration defaults without contacting inference services."""
import pytest

from core.dm_pipeline_v2 import DMPipelineV2
from core.ruleset import get_preset_ruleset


class CaptureRouter:
    def __init__(self):
        self.kwargs = {}

    async def generate_text_stream(self, prompt, **kwargs):
        self.kwargs = kwargs
        yield "A quiet wind rises."


@pytest.mark.asyncio
@pytest.mark.parametrize("override,expected", [(None,200),("240",240)])
async def test_reader_pacing_default_and_override(monkeypatch, override, expected):
    if override is None:
        monkeypatch.delenv("DND_STORY_MAX_TOKENS", raising=False)
    else:
        monkeypatch.setenv("DND_STORY_MAX_TOKENS", override)
    router = CaptureRouter()
    pipeline = DMPipelineV2(router)
    result = [token async for token in pipeline.stream_turn(
        ruleset=get_preset_ruleset("dnd_5e_lite"),
        state_snapshot="A quiet village",
        recalled_snippets=[],
        history_text="",
        player_input="I look around.",
        intent="investigate",
    )]
    assert result == ["A quiet wind rises."]
    assert router.kwargs["max_tokens"] == expected
    assert "35–65 words" in router.kwargs["system_prompt"]
