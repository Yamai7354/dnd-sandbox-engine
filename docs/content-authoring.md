# Fantasy content ownership, templates and authoring

**Frozen F3 baseline:** `4b04195`. NOESIS supports constrained fantasy content and a small mounted authoring surface, not general arbitrary runtime law authoring.

## Reference content is not canonical game state

```mermaid
flowchart TD
    Cat[(catalog.db: source templates and taxonomy)] --> Spec[World specialization with provenance]
    Local[Explicit local author template] --> Spec
    Spec --> W[(World-scoped template snapshot)]
    W --> Inst[Instantiate a distinct content identity]
    Inst --> State[(World-local instance and mechanical state)]
    W -->|Explicit personal promotion helper| Library[(Campaign personal template library)]
    Library -.->|Reuse by explicit design| Spec
    State --> View[Discovery-safe player projection]
    State --> Graph[KG projection with provenance]
```

`template_inheritance.py` defines `WorldTemplateRecord` and `ContentInstance`, catalog specialization, local templates, instance IDs, scoped storage and explicit promotion helpers. These are code contracts, not a claim that every helper has a player UI or every blueprint item is materialized through one generic runtime. Template names alone do not identify mutable objects across worlds. Record version/source provenance and keep existing worlds pinned to their own compiled content. Artwork is a separate registry; see [asset workshop](artwork-workshop.md).

## Player and author authority

```mermaid
flowchart TD
    Player[Ordinary player action] --> Rules[Existing affordances and typed rules]
    Rules --> Commit[Valid canonical consequence]
    Host[Direct local host author request] --> Grant[Server-created scoped author grant]
    Grant --> Preview[Preview item template and plan hash]
    Preview --> Apply[Apply with current plan hash]
    Apply --> Validate[Validate category, uniqueness, scope and blueprint integrity]
    Validate -->|Valid| Canon[Record template and canon amendment]
    Validate -->|Invalid or stale| Reject[Reject]
    Canon --> State[(Canonical world scope)]
    Commit --> State
```

The mounted `/api/v2/author/items/preview` and `/author/items/apply` routes require a direct local host connection without proxy headers, plus the applicable invite-token check. The server issues the author grant for the active campaign/world/branch; a player cannot obtain it by declaring an author role in normal narration. Preview validates the item against current constraints and returns a plan hash; apply recomputes and checks that plan before mutation. Authoring a template is not the same as buying, equipping or conjuring an inventory instance. No general author UI or universal rule amendment route is claimed here.

`authoring_modes.py` also defines source-event verification and explicit canon amendment records. Reserved historical materialization is an independently mounted research/author helper (`/emergence/materialize`); it is not the normal event-driven governance dispatcher. A valid source event must be in the correct world/branch for the guarded materialization path. See [governance](agent-governance.md) for normal autonomous proposals and [guided creation](guided-world-creation.md) for initial constraints.

## Switches and experimentation boundaries

`switch_manifest.py` computes configuration hashes and validates updates/dependencies for existing `GovernanceSwitches`. `/governance/status` and `/governance/switches` expose the current governance configuration. Save snapshots include the switches and manifest. Policy selection is not authority to disable canonical invariants: the gateway guards scope, revision, permissions, resource and proposal rules independently. A shadow proposal is evidence, not an applied action. F4 must use supported switches or isolated test doubles; do not add a new production toggle merely for a research experiment.

**Evidence:** F1 includes catalog/inheritance, fantasy exclusions, authoring and switch tests; no live authoring, generalized content authoring UI or unsupported rule compiler was proven. Sources: `catalog_db.py`, `template_inheritance.py`, `authoring_modes.py`, `switch_manifest.py`, `world_blueprint.py`, `src/api/v2_routes.py`, `tests/test_p11_fantasy_foundation.py`, `test_p13_p14_living_authoring.py`, `test_p11_p16_integrated_acceptance.py`.
