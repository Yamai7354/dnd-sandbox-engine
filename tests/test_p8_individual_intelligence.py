"""Isolated acceptance tests for P8 Individual Intelligence (DND-053–056)."""

from __future__ import annotations

from core.governance.cognition import (
    ActorCognitionProfile,
    DeterministicActorReasoner,
    adapt_from_experience,
    assign_tier,
    build_actor_context,
    compute_actor_pressure,
    invalidate_premise,
    migrate_npc_to_profile,
    perceive_event,
    transfer_hearsay,
)
from core.living_world import NPCActor, WorldEvent


def test_dnd053_shared_profile_and_npc_migration():
    npc = NPCActor(npc_id="n1", name="Bram", goals=["guard gate"], knowledge=["gate is cracked"], relationships={"player": 5})
    human = migrate_npc_to_profile(npc, kind="humanoid")
    wolf = ActorCognitionProfile(actor_id="w1", kind="animal", needs={"safety": 0.9}, active_goals=["protect den"])
    dragon = ActorCognitionProfile(actor_id="d1", kind="intelligent_creature", willingness={"cooperate": 0.1}, active_goals=["hoard relics"])

    assert human.migrated_from_npc is True
    assert human.dispositions["player"] == 0.5
    assert wolf.kind == "animal"
    assert dragon.is_willing("cooperate") is False


def test_dnd054_perception_hearsay_isolation_and_premise_invalidation():
    a = ActorCognitionProfile(actor_id="a1", active_goals=["patrol"])
    b = ActorCognitionProfile(actor_id="b1", active_goals=["trade"])
    local_ev = WorldEvent(event_id="EV-LOCAL", kind="player_action", title="Grain wagon stolen at dock", location="dock", status="resolved", discoverable=True)
    secret_ev = WorldEvent(event_id="EV-SECRET", kind="faction_action", title="Secret vault code is 9912", location="vault", status="resolved", discoverable=False)

    c1 = perceive_event(a, "dock", local_ev, world_time=10)
    assert c1 is not None and c1.source_kind == "direct"
    assert perceive_event(a, "vault", secret_ev, world_time=10) is None
    assert perceive_event(b, "market", local_ev, world_time=10) is None

    # Hearsay preserves provenance & decays confidence
    relayed = transfer_hearsay(a, b, c1.claim_id, world_time=12)
    assert relayed is not None
    assert relayed.source_kind == "hearsay"
    assert relayed.source_actor_id == "a1"
    assert relayed.confidence < c1.confidence

    # Premise invalidation marks belief non-current without erasing history
    assert invalidate_premise(b, "EV-LOCAL") == 1
    assert len(b.beliefs.claims) == 1
    assert b.beliefs.claims[0].is_current is False


def test_dnd055_dnd056_selective_reasoning_divergence_and_adaptation():
    reasoner = DeterministicActorReasoner()
    p1 = ActorCognitionProfile(actor_id="a1", active_goals=["protect harbor"], needs={"safety": 0.9})
    p2 = ActorCognitionProfile(actor_id="a2", active_goals=["collect fees"], needs={"safety": 0.2})

    assert assign_tier(compute_actor_pressure(p1, has_new_evidence=True)) in ("active", "prominent")
    assert assign_tier(compute_actor_pressure(p2), adaptive=False) == "background"

    d1 = reasoner.reason(build_actor_context(p1), 0.9)
    d2 = reasoner.reason(build_actor_context(p2), 0.2)
    assert d1["action"] != d2["action"]

    # Bounded experiential adaptation diverges identical profiles
    base_a = ActorCognitionProfile(actor_id="x1")
    base_b = ActorCognitionProfile(actor_id="x2")
    adapt_from_experience(base_a, target_id="player", disposition_delta=10.0, routine="greet_warmly")
    adapt_from_experience(base_b, target_id="player", disposition_delta=-10.0, routine="avoid_player")
    assert base_a.dispositions["player"] == 0.25
    assert base_b.dispositions["player"] == -0.25
    assert base_a.learned_routines != base_b.learned_routines
