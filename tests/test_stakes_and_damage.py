"""Focused tests for real stakes: no-menu DM rules, HP damage, and death."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.dm_pipeline_v2 import DMPipelineV2
from core.ruleset import get_preset_ruleset


class _StubRouter:
    async def generate_text(self, *_args, **_kwargs) -> str:
        return ""


def test_system_prompt_forbids_multiple_choice_retry_loops_and_meta_echo() -> None:
    pipeline = DMPipelineV2(llm_router=_StubRouter())
    prompt = pipeline.build_system_prompt(get_preset_ruleset("dnd_5e_lite"))
    assert "NO MULTIPLE-CHOICE MENUS" in prompt
    assert "NO STALLING OR RETRY LOOPS" in prompt
    assert "NO META ECHOING" in prompt
    assert "HONOR DAMAGE & DEATH" in prompt
