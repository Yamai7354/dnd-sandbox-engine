# Guided world creation and world-aware heroes

**Current implementation:** frozen F3 baseline `4b04195`. This guide covers the mounted guided creator, rather than the older freeform helper route or the aspirational Genesis design.

## Creation pipeline

```mermaid
flowchart TD
    U[WorldCreatorPanel: concept, genre and branch] --> D[Create campaign-scoped draft]
    Cat[(Reference catalog)] --> Q[Catalog-derived questions]
    D --> Q
    Q --> P[Decisions, lore and fantasy constraints]
    P --> H{Current draft hash and valid required decisions?}
    H -->|No| P
    H -->|Yes| B[Build deterministic reviewed blueprint]
    B --> R[Store review hash and blueprint]
    R --> O[Public summary and viable hero options]
    O --> L[Launch with expected hash and hero selection]
    L --> V{Matching review and valid hero?}
    V -->|No| X[Reject without activating new save]
    V -->|Yes| C[Compile world and initialize scoped hero and inventory]
    C --> DB[(Runtime database)]
    DB --> S[Activate new world and enter scene]
```

`WorldCreationDraft` stores revision, seed, profile, genre/branch mode, concept, style, constraints, decisions and lore facts. Branch modes include standard, custom, random and unknown variant. The review digest covers draft content and revision, not just the name. Decisions distinguish `defined`, `inherited`, `delegated`, `excluded`, `hidden` and `unresolved`; a private author preview is separate from the public summary. Hidden is not a permission offered by the mounted player PATCH route. Lore conflicts and required unresolved choices block review.

| Step | Mounted endpoint | Contract |
| --- | --- | --- |
| Start | POST `/api/v2/creation/drafts` | Save draft in active campaign; return summary/questions |
| Read/edit | GET/PATCH `/api/v2/creation/drafts/{draft_id}` | PATCH requires `expected_hash`; stale returns 409; invalid choices return 400 |
| Review | POST `/api/v2/creation/drafts/{draft_id}/hero-options` | Exact hash; build validated blueprint, store review, expose safe summary and hero options |
| Launch | POST `/api/v2/creation/drafts/{draft_id}/launch` | Exact current review; generate/validate hero, compile and initialize new scope; then activate |

`world_creation_draft.py` owns questions and lore import; `fantasy_constraints.py` owns supported setting bounds; `world_genesis.py` and `world_compiler.py` build and materialize structured content; `world_aware_hero.py` limits species, class, magic and provenance-aware gear. The launch route uses the reviewed blueprint, not an unreviewed second generation.

## Content provenance and exclusions

```mermaid
flowchart LR
    G[Genre defaults] --> C[World constraints]
    D[Explicit player decisions] --> C
    L[Lore facts and conflicts] --> V[Validation]
    C --> V
    Cat[(Catalog templates)] --> Gen[Staged generation]
    V --> Gen
    Gen --> BP[Validated blueprint]
    BP --> H[Hero option filtering]
    BP --> W[World materialization]
    H --> W
```

The current route requires a region, settlement, factions and tone. Only the magic-tradition question may be explicitly excluded as a question; broader supported category exclusions are supplied in structured constraints. Magic exclusions update the magic decision, and the generator omits disallowed content rather than relying on narration. Unsupported concepts are not new executable laws. `catalog.db` provides reference templates; authored or generated runtime instances are world-specific. See [content authoring](content-authoring.md).

## Verified and unverified

- The P11-P16 remediation and F1 tests cover monster/weapon exclusions, stale draft hashes, invalid hero choices, lore conflict/hidden-decision behavior and world identity. F2 browser created a no-magic world, filtered professions, talked/traveled and resumed at Mill Pond. See [release verification](reports/noesis-release-verification.md).
- The full custom world browser flow used offline inference substitutes; actual live narration has not been validated. Raw catalog IDs in the creator and raw JSON in the offline fixture's initial prose were documented as minor limitations. Compile profiles exist in draft schema but have no explicit selector in the current UI.
- A world blueprint is not a generic law compiler; not every arbitrary generated entity has a scene interaction. The authored starter path has specific local affordances.

Sources: `src/api/v2_routes.py` creation routes, `src/core/world_creation_draft.py`, `fantasy_constraints.py`, `world_aware_hero.py`, `world_genesis.py`, `world_compiler.py`, `client/src/components/WorldCreatorPanel.jsx`; tests `test_p12_guided_creation.py`, `test_p11_p16_integrated_acceptance.py`.
