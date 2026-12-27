# P8 Individual Intelligence Report (DND-053 – DND-056)

- **Date:** 2026-12-27
- **Section:** P8 Individual Intelligence (`DND-053` through `DND-056`)
- **Status:** Complete — **3/3** P8 isolated acceptance tests passed (`0` live model calls).

## Deliverables

| Ticket | Implementation | Key Behavior Verified |
| --- | --- | --- |
| DND-053 | `src/core/governance/cognition.py` (`ActorCognitionProfile`, `migrate_npc_to_profile`) | Common schema for `humanoid`, `animal`, and `intelligent_creature`; independent `mechanical_ability`, `actual_skills`, `perceived_capability`, and `willingness`; non-destructive migration from `NPCActor`. |
| DND-054 | `cognition.py` (`perceive_event`, `transfer_hearsay`, `invalidate_premise`, `build_actor_context`) | Direct observation requires co-location or targeting and `discoverable=True`; attributable hearsay decays confidence; premise invalidation preserves claim history; context excludes world secrets and other minds. |
| DND-055 | `cognition.py` (`ActorReasonerProtocol`, `DeterministicActorReasoner`, `compute_actor_pressure`, `assign_tier`) | Pressure separated from compute availability; `dormant`/`background`/`active`/`prominent` tiers with configurable thresholds; MCR-compatible protocol seam without coupling to MCR. |
| DND-056 | `cognition.py` (`ActorActivity`, `adapt_from_experience`) | Tracks `intended_action`, `attempted_action`, `committed_event_id`, pause/resume/interruption; bounded experiential adaptation (`max_step=0.25`) diverges identical starting profiles without rewriting seed identity. |

## Verification

- `tests/test_p8_individual_intelligence.py`: **3 passed** (part of 15 passed in 1.39s).
- Live model calls: `0`.

## Notes & Limitations

- Activation thresholds (`0.5` active, `0.8` prominent, `0.15` aging/turn) are configurable calibration knobs, not claimed optimal.
- Novel-fact base-model leakage tests require opt-in live LLM evaluation (see P10).
