# P16 Implementation Report — Starter Expansion and Friend-Ready Release (`DND-087`–`DND-090`)

**Date:** 2026-12-27 | **Scope:** Reusable Starter Registry, Second Starter (`The Dying Kingdom`), Regressions, Friend-Ready Handoff

## Summary

- **DND-087 (Starter Registry + Second Playable Starter):** Added `dying_kingdom_blueprint()` and `build_starter_blueprint()` dispatcher in `src/core/starter_adventures.py`. Both `open_road` (`Stoneglass Harbor`) and `dying_kingdom` (`The Dying Kingdom`) compile to isolated sessions with zero cross-world bleed in titles, locations, NPCs, or creatures.
- **DND-088 (Remaining Starters Gated):** `lurking_dark`, `blood_and_iron`, `courts_and_daggers`, and `long_wander` remain explicitly labeled `available: False` (previews) and raise `ValueError("not currently playable")` if invoked directly.
- **DND-089 (Release Regressions):** Combined isolated suite covering P11–P16 plus Stoneglass governed playtest, `catalog.db`, and diagnostics anchors executed with zero live model calls and temporary SQLite databases.
- **DND-090 (Friend-Ready Handoff):**
  - Launch locally with `start.bat` (port `8001`); diagnostics remain local-only at `http://localhost:8001/?diagnostics=1` or `#diagnostics`.
  - Keep `CLOUDFLARE_TUNNEL_ENABLED=false` unless remote play is explicitly configured with `DND_INVITE_TOKEN`.
  - Human playtest rubric items (live narration pacing, visual coherence across mobile/desktop viewports, and Lighthouse dark-beacon artwork note) remain explicitly documented as manual checks.
  - MSR remains deferred and is not a dependency.

Live databases and sibling repositories were not modified.
