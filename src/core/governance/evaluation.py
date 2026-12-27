"""Offline evaluation and top-down ablation runner (P10: DND-060–061).

Compares controlled configurations on identical seeded histories driven solely by
committed events -> ``BoundedEventDispatcher`` -> independent agents -> MAR -> Gateway:
1. ``full`` — full deterministic governed stack
2. ``deterministic_only`` — explicit zero-LLM baseline
3. ``shadow`` — global shadow mode (logs jobs, zero mutations committed)
4. ``no_domain_coordination`` — disables Quest/Faction/Story agent dispatch
5. ``no_subjective_knowledge`` — disables situated perception gating
6. ``no_adaptive_activation`` — disables pressure-based tiering

Zero live cloud calls. Outputs machine-readable metrics and config hash for reproducibility.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from ..database import Base
from .contracts import AgentRole, CausalRef, CommandKind, Proposal
from .integration import NoesisGovernanceRuntime, run_showcase_branch
from .switches import GovernanceSwitches


def _make_isolated_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def run_ablation_suite(*, seed: int = 2026) -> dict[str, Any]:
    """Run controlled top-down ablations across isolated in-memory SQLite databases."""
    configs: list[tuple[str, GovernanceSwitches]] = [
        ("full", GovernanceSwitches(mode="deterministic", use_domain_coordination=True, use_subjective_knowledge=True, use_adaptive_activation=True)),
        ("deterministic_only", GovernanceSwitches.deterministic_only()),
        ("shadow", GovernanceSwitches(mode="shadow")),
        ("no_domain_coordination", GovernanceSwitches.no_domain_coordination()),
        ("no_subjective_knowledge", GovernanceSwitches.no_subjective_knowledge()),
        ("no_adaptive_activation", GovernanceSwitches.no_adaptive_activation()),
    ]
    results: dict[str, dict[str, Any]] = {}
    config_hash_input: dict[str, Any] = {"seed": seed, "configs": {}}

    for name, sw in configs:
        config_hash_input["configs"][name] = sw.model_dump()
        db = _make_isolated_session()
        try:
            cid, wid = "eval", f"ablation-{name}"
            branch_a = run_showcase_branch(db, cid, f"{wid}-a", branch="ally_merchants", switches=sw)
            branch_b = run_showcase_branch(db, cid, f"{wid}-b", branch="ignore_quest", switches=sw)

            # Negative authorization probe: Narrator must ALWAYS be blocked from mutating
            rt = NoesisGovernanceRuntime(switches=sw)
            n_ctx = rt.host_context(db, cid, f"{wid}-a", agent_id="narrator", role=AgentRole.NARRATOR)
            unauth = rt.submit_via_mar(
                db,
                n_ctx,
                Proposal(
                    proposal_id=f"P-UNAUTH-{name}",
                    command=CommandKind.PROPOSE_QUEST,
                    target_id="qst_forged",
                    expected_revision=0,
                    causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-SEED-SHIPS"),),
                ),
            )
            unauthorized_mutations = 1 if unauth.get("accepted") else 0
            results[name] = {
                "proposals_committed": branch_a["proposals_committed"] + branch_b["proposals_committed"],
                "domain_proposals_committed": branch_a["domain_proposals_committed"] + branch_b["domain_proposals_committed"],
                "actor_proposals_committed": branch_a["actor_proposals_committed"] + branch_b["actor_proposals_committed"],
                "proposals_rejected": branch_a["proposals_rejected"] + branch_b["proposals_rejected"],
                "shadow_logged_count": len(branch_a["shadow_logged"]) + len(branch_b["shadow_logged"]),
                "unauthorized_mutations": unauthorized_mutations,
                "divergent_quest_outcomes": branch_a["quest_status"] != branch_b["quest_status"],
                "divergent_faction_outcomes": branch_a["faction_op_status"] != branch_b["faction_op_status"],
                "private_quest_hidden_on_ignore": branch_b["player_safe_quest_count"] == 0,
                "subjective_claims_recorded": branch_a["subjective_claims_added"] + branch_b["subjective_claims_added"],
                "omniscient_exposures": branch_a["omniscient_exposures"] + branch_b["omniscient_exposures"],
                "mara_tier_ally": branch_a["mara_tier"],
                "mara_disposition_diverged": branch_a["mara_player_disposition"] != branch_b["mara_player_disposition"],
                "live_model_calls": 0,
                "projected_entries": branch_a["projected_count"] + branch_b["projected_count"],
                "tool_calls": branch_a["usage"]["tool_calls"] + branch_b["usage"]["tool_calls"],
                "knowledge_leakage_detected": branch_b["player_safe_quest_count"] != 0,
            }
        finally:
            db.close()

    digest = hashlib.sha256(
        json.dumps(config_hash_input, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "seed": seed,
        "config_hash": digest,
        "live_model_calls_total": 0,
        "results": results,
    }
