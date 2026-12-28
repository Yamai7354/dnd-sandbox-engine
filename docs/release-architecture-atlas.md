# NOESIS — Frozen release architecture atlas

**Baseline:** `4b04195` (F3 closure, 2026-12-28). This is documentation of the existing game, not a new design or an MSR implementation. [Release evidence](reports/noesis-release-verification.md) distinguishes offline fixtures from live model/remote play, which remain untested. F4 has not started.

## System boundaries

```mermaid
flowchart TB
    subgraph UX[Player interface]
        Menu[Launch and resume]
        Creator[World creator and hero]
        Scene[Scene and nearby actions]
        Panels[Map, hero, journal, artwork, rules, dice]
    end
    Menu --> API[FastAPI v2]
    Creator --> API
    Scene --> API
    Panels --> API
    API --> Build[Draft review or authored starter compiler]
    API --> Action[Scoped action and turn execution]
    Build --> State[(Canonical runtime SQLite)]
    Action --> Tick[Turn-driven world tick]
    Action --> State
    Tick --> State
    State --> Jobs[Durable postcommit queue]
    Jobs --> Causal[Situated causal delivery]
    Causal --> Gov[Bounded actor and domain governance]
    Gov --> Gateway[Validated gateway]
    Gateway --> State
    Gateway --> Outbox[KG outbox]
    Jobs --> Memory[Episode admission and projection]
    Outbox --> Graph[(KGK and derived graph)]
    Memory --> Graph
    Memory -.-> Vector[(Optional vector index)]
    State --> Projection[Player-safe projection]
    Projection --> UX
    API -.-> Diagnostics[(Diagnostics trace DB)]
    Causal -.-> Diagnostics
    Jobs -.-> Diagnostics
    Diagnostics --> Inspector[Host-facing inspector]
    API -.-> Models[Configured inference and optional speech]
```

The canonical database owns state; model and agent output proposes or narrates, not silently applies arbitrary changes. Time advances on supported gameplay actions and explicit wait, not polling. One active world context per application process; not a concurrent multiplayer runtime. For local-only operation see [launch guide](noesis-launch-guide.md); the ordinary launcher is **not** the offline deterministic test environment.

## Navigation and authority

```mermaid
flowchart LR
    M[Main menu] --> S[Starter or custom creation]
    M --> R[Resume existing world]
    S --> G[Scene]
    R --> G
    G <--> N[Nearby interaction]
    G <--> P[Map, Hero, Journal]
    G <--> T[Artwork, Rules, Dice]
    G --> M
    N --> A[Action request]
    P --> A
    A --> V[Validate scoped mechanics]
    V --> C[Commit and refresh]
    C --> G
    D[Explicit diagnostics URL] --> I[Inspect traces, ecology, jobs and causal ledger]
    I -->|Explicit scoped retry only| J[Job recovery]
```

Source: `client/src/App.jsx`, `LaunchMenu.jsx`, `WorldCreatorPanel.jsx`, `ChatPanel.jsx`, `SceneObjects.jsx`, `CharacterPanel.jsx`, `WorldMapPanel.jsx`, `JournalPanel.jsx`, `DiagnosticsPanel.jsx`, and `src/api/v2_routes.py`. Panel visibility does not grant new mechanical or author authority. Diagnostics is not part of the normal player navigation.

## Feature map and evidence

| Area | Current guide | Evidence / boundary |
| --- | --- | --- |
| Starter launch, discovery, authored adventure | [Launch flow](noesis-launch-flow.md), [Stoneglass](stoneglass-opening.md) | F2 browser: two starters, resolved quest, two encounter approaches, switch-back; four previews remain disabled |
| Guided creator | [Creation contract](guided-world-creation.md) | F2 no-magic world launched, played and resumed; arbitrary mechanics not supported |
| Runtime scope and saves | [Session persistence](session-persistence.md) | F1 save/undo/reset API tests, F2 world resume; not a distributed backup |
| Fantasy catalog and authoring | [Content ownership](content-authoring.md) | Existing constraints, local item author routes and tests; not universal authoring |
| Action, time, ecology | [Player resolution](player-action-resolution.md), [Living world](living-world-runtime.md) | Server-owned mechanics, bounded time and population/individual behavior; no wall-clock evolution |
| Agents and causality | [Governance](agent-governance.md), [Causal distribution](causal-event-distribution.md) | F2 inspector observed 13 delivered causal facts, 0 pending; pilot did not show policy superiority |
| Recovery and memory | [Postcommit](postcommit-runtime.md), [Memory](memory-and-admission.md), [KG contracts](kg-contracts.md) | Fault injection and scoped retry; external calls not exactly once, cross-store atomicity not guaranteed |
| Observability | [Diagnostics](diagnostics-and-analytics.md) | F2 restored mobile controls and diagnostics wrapping; diagnostic display is not state authority |
| Release/operations | [Launch guide](noesis-launch-guide.md), [Release report](reports/noesis-release-verification.md) | F1 170/170 on `eea4f8f`; F2 CSS-only change, 19/19 targeted, build and browser checks; owner-approved full-rerun waiver |

## NOESIS to MSR: no runtime extraction

```mermaid
flowchart LR
    N[Frozen NOESIS F3 checkpoint] --> T[Isolated bounded F4 experiments]
    T --> E[Observed outcomes and negative results]
    E --> H[F5 indexed evidence and hypotheses]
    H --> R[Proposed MSR requirements and reusable test contracts]
    R -.->|Owner separately authorizes| M[Independent future MSR]
    N -.->|No dependency or automatic refactor| M
```

Treat the diagrams as maps of documented ownership and flows, not measured proof of long-horizon emergence. MSR stays deferred; see [finish plan](noesis-finish-plan.md) and [MSR design](msr/README.md).
