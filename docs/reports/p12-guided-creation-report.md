# P12 Implementation Report — Guided World and Character Creation (`DND-068`–`DND-072`)

**Date:** 2026-12-27 | **Scope:** Adaptive Creation Draft, Catalog-Driven Questions, Lore Import, Atomic Review, World-Aware Hero Validation

## Summary

- **DND-068 (Adaptive Creation Draft):** Added `src/core/world_creation_draft.py` with `WorldCreationDraft`, typed `CreationDecision` (`defined`, `inherited`, `delegated`, `excluded`, `hidden`, `unresolved`), genre branches (`standard`, `custom`, `random`, `unknown_variant`), revision tracking, and separate `public_summary()` vs `author_preview()`.
- **DND-069 (Catalog-Driven Question Selection):** Added `derive_next_questions()` querying `CatalogDB` taxonomy and examples while omitting already-answered and excluded categories.
- **DND-070 (Lore Markdown Import):** Added `import_lore_markdown()` parsing bounded UTF-8 (`MAX_LORE_BYTES = 64_000`) Markdown/TXT strictly as data with section provenance, coverage flags, and conflict detection (e.g., magic mentions when `magic_level='none'`).
- **DND-071 (Atomic Draft Review & Compile):** Added `compile_approved_draft()` binding compilation to exact `draft_hash` and blocking unresolved decisions or constraint errors without touching any active save.
- **DND-072 (World-Aware Hero Creation):** Added `src/core/world_aware_hero.py` providing `get_world_hero_options()`, `validate_hero_for_world()`, and deterministic `build_random_hero()` constrained to the compiled world's allowed species, magic level, and provenanced gear.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_p12_guided_creation.py -q --basetemp e:\ai\dnd\.pytest_tmp_p12
# Result: 4 passed in 7.61s
```

Live databases and sibling repositories were not modified.
