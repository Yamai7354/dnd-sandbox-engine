"""Isolated acceptance tests for P10 Evaluation and Top-Down Ablations (DND-060–062)."""

from __future__ import annotations

from core.governance.evaluation import run_ablation_suite
from core.governance.switches import GovernanceSwitches


def test_global_shadow_mode_caps_deterministic_and_active():
    sw = GovernanceSwitches(
        mode="shadow",
        domain_modes={"quest": "active", "faction": "deterministic", "story": "disabled"},
    )
    assert sw.effective_mode("quest") == "shadow"
    assert sw.effective_mode("faction") == "shadow"
    assert sw.effective_mode("story") == "disabled"
    assert sw.can_mutate("quest") is False
    assert sw.can_mutate("faction") is False


def test_dnd060_dnd061_ablation_suite_is_deterministic_and_differentiates_switches():
    run1 = run_ablation_suite(seed=2026)
    run2 = run_ablation_suite(seed=2026)

    assert run1["config_hash"] == run2["config_hash"]
    assert run1["results"] == run2["results"]
    assert run1["live_model_calls_total"] == 0

    for name, metrics in run1["results"].items():
        assert metrics["unauthorized_mutations"] == 0, f"{name} allowed unauthorized mutation"
        assert metrics["knowledge_leakage_detected"] is False, f"{name} leaked private quest"
        assert metrics["live_model_calls"] == 0

    full = run1["results"]["full"]
    shadow = run1["results"]["shadow"]
    no_coord = run1["results"]["no_domain_coordination"]
    no_subj = run1["results"]["no_subjective_knowledge"]
    no_adapt = run1["results"]["no_adaptive_activation"]

    # Full run produces real autonomous divergent outcomes and subjective claims
    assert full["proposals_committed"] > 0
    assert full["divergent_quest_outcomes"] is True
    assert full["subjective_claims_recorded"] > 0
    assert full["omniscient_exposures"] == 0
    assert full["mara_tier_ally"] in ("active", "prominent")

    # Shadow mode logs jobs and commits ZERO mutations
    assert shadow["proposals_committed"] == 0
    assert shadow["shadow_logged_count"] > 0
    assert shadow["projected_entries"] == 0

    # Disabling domain coordination genuinely prevents domain agents from running,
    # while individual actors still act through the gateway.
    assert no_coord["domain_proposals_committed"] == 0
    assert no_coord["actor_proposals_committed"] > 0
    assert no_coord["divergent_quest_outcomes"] is False
    assert no_coord["divergent_faction_outcomes"] is False

    # Disabling subjective knowledge disables situated claims and records omniscient exposure
    assert no_subj["subjective_claims_recorded"] == 0
    assert no_subj["omniscient_exposures"] > 0

    # Disabling adaptive activation forces Mara to stay in background tier
    assert no_adapt["mara_tier_ally"] == "background"
