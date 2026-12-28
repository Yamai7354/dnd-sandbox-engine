# P14 Implementation Report — Continuous World Authoring (`DND-078`–`DND-080`)

**Date:** 2026-12-27 | **Scope:** Player vs World-Author Modes, Canon Materialization Hardening, Feature-Switch Manifest

## Summary

- **DND-078 (Player vs Author Modes):** Added `src/core/authoring_modes.py` with explicit host-owned `ScopedGrant`, `make_player_grant()`, `make_author_grant()`, and `authorize_content_proposal()` blocking player impersonation of world-author content creation or rule amendments.
- **DND-079 (Canon Materialization & Supersession):** Added `verify_source_event_exists()` confirming authorizing `source_event_id` exists in the exact `(campaign_id, world_id, branch_generation)` scope, `deterministic_materialization_id()`, and forward-only `record_canon_amendment()` with provenance.
- **DND-080 (Feature-Switch Manifest):** Added `src/core/switch_manifest.py` enforcing `NON_DISABLEABLE_GUARANTEES` (`revision_integrity`, `inventory_integrity`, `player_privacy`, `branch_isolation`), `SWITCH_DEPENDENCIES`, stale `expected_hash` rejection, and truthful manifest reporting (`shadow_commits_allowed: False`, `msr_dependency: False`).

## Verification

Verified in `tests/test_p13_p14_living_authoring.py` (isolated SQLite, zero live inference calls).
