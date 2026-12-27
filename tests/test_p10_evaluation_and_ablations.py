"""Isolated acceptance tests for P10 Evaluation and Top-Down Ablations (DND-060–062)."""

from __future__ import annotations

from core.governance.evaluation import run_ablation_suite


def test_dnd060_dnd061_ablation_suite_is_deterministic_and_safe():
    run1 = run_ablation_suite(seed=2026)
    run2 = run_ablation_suite(seed=2026)

    assert run1["config_hash"] == run2["config_hash"]
    assert run1["results"] == run2["results"]
    assert run1["live_model_calls_total"] == 0

    for name, metrics in run1["results"].items():
        assert metrics["unauthorized_mutations"] == 0, f"{name} allowed unauthorized mutation"
        assert metrics["knowledge_leakage_detected"] is False, f"{name} leaked private quest"
        assert metrics["live_model_calls"] == 0

    assert run1["results"]["full"]["divergent_quest_outcomes"] is True
    assert run1["results"]["full"]["divergent_faction_outcomes"] is True
    assert run1["results"]["no_adaptive_activation"]["mara_tier_ally"] == "background"
