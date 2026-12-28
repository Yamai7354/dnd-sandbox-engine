# NOESIS finish plan and MSR research handoff

**Date:** 2026-12-28 | **Status:** F0-F3 closed at `4b04195` (offline-verified RC; live play unverified). F4/F5 not started. [Release evidence](reports/noesis-release-verification.md) is authoritative for completed tests; remaining research scope and stop rules below are unchanged.

## 1. Destination and operating rules

NOESIS finishes as an original, single-player, turn-driven fantasy RPG with a complete Stoneglass adventure, persistent saves, a constrained world creator and a bounded living world. The Dying Kingdom is the second starter if its existing launch/play/save path passes; the four remaining starters may stay previews. MSR remains an independent future research runtime, not a NOESIS prerequisite or adapter. See [original release roadmap](noesis-fantasy-roadmap.md) and [deferred MSR specification](msr/README.md).

This is the final execution sequence for the existing release backlog, not a new expansion phase. Do not reopen completed phases wholesale. Check existing ticket evidence and actual behavior before touching code. Once the owner approves this plan, new work must map to a gate below. Do not silently expand scope, add dependencies, or treat a research result as authorization to modify the game.

| Can fix now | Must defer to MSR or later NOESIS release |
|---|---|
| Reproducible game crash, broken supported action, corrupt or cross-world save, secret-state leak, incorrect rules or authoritative consequences, blocked recovery, failed release criterion | Universal law/action compiler, real-time clock, general simulation adapters, new cognition or orchestration, generalized migration/ecology, extra starter campaigns, diagnostics redesign, new procedural plot architecture |
| Minimal isolated test harness, fixtures and evidence export | Research platform, persistent experiment UI, background simulation worker, external model-powered evaluation, new runtime toggles just for experiments |

Every defect proposed for a fix must include the reproduction, expected behavior, affected release criterion and least invasive change. If a repair needs a new subsystem or materially changes an existing contract, stop and obtain owner approval. Nonblocking research weaknesses go to the handoff, not the NOESIS implementation queue. No live model calls, remote exposure, production data writes, sibling repo changes or new spending without separate approval. Preserve user work and exclude secrets, runtime saves, generated caches and temporary databases from commits.

```mermaid
flowchart TD
    A[ F0: checkpoint and freeze ] --> B[ F1: isolated regression gate ]
    B --> C[ F2: actual player journey ]
    C --> D[ F3: release packaging and decision ]
    C -.->|reproducible blocker| X[Minimal fix and regression]
    B -.->|reproducible blocker| X
    X --> B
    D --> E[ F4: bounded offline MSR experiments on frozen NOESIS ]
    E --> F[ F5: research handoff and STOP ]
    E -.->|research limitation| Y[MSR requirement or open question]
    Y --> F
    F -.->|only after explicit owner restart| G[Separate MSR project]
```

## 2. Fixed execution gates

### F0 — Preserve the current prototype (next action)

Execution handoff: [F0 Antigravity assignment](design/noesis-f0-handoff.md), including selective staging manifest, checkpoint report and stop conditions.

- [ ] Review `git status` and diff against `d3fb707`; identify source/docs/tests from the durable postcommit and causal distribution passes. Preserve unrelated `start.bat` changes, temporary pytest directories and the local DB backup; do not clean or stage them indiscriminately.
- [ ] Record baseline commit, tracked diff inventory, current architecture limitations and test evidence. Obtain a clean reproducible checkpoint of the intended project changes using selective staging/commit with owner cooperation if repository metadata is not writable. Never hard reset or force-push.
- [ ] Freeze feature scope. No new gameplay or simulation systems until after release decision; a blocker fix is not permission to extend surrounding architecture.

**Exit:** identified checkpoint and scope freeze; remaining tasks traceable to gates below. Currently the causal/postcommit implementation is uncommitted. Evidence: [recovery report](reports/postcommit-recovery.md), [causal report](reports/causal-event-distribution.md).

### F1 — Release regression and storage isolation (DND-089)

- [ ] Establish a genuinely isolated backend test environment, with temp DB and mocks for inference/KG/vector calls; verify test app imports and configuration do not open the real campaign DB or reach shared services. Record isolation checks before running the full suite. If isolation is not feasible, stop and report exact blocked coverage.
- [ ] Run the complete isolated backend suite and `npm run build` from `client/`. Record command, revision, counts, failures/skips, warnings and isolation proof. Do not count skipped tests as passed.
- [ ] Regress world constraints/exclusions, starter identity/isolation, inventory and rule checks, author and actor authority, knowledge/privacy, save/restore/undo, causal dedupe/lineage/budget/depth and fault recovery. Existing focused tests are inputs, not a substitute for the full run.
- [ ] Fix only confirmed release blockers with a regression test; rerun affected tests and full gate before closing. Classify unrelated limitations as deferred with evidence.

**Exit:** full applicable offline suite and production build pass, no unexplained failing or skipped required coverage, no production DB/service mutation. A partial run is not a pass.

### F2 — Actual game journey (DND-086, DND-087, creator coverage)

Use an isolated app with deterministic inference fixtures and the real UI (not just API unit tests). Test on desktop and a mobile viewport. Record exact reproduction steps, expected/actual behavior, screenshots where useful, and defects by severity.

- [ ] Stoneglass: main menu → select/create hero → enter campaign → talk/inspect/travel → trade and equip → encounter and resolve it → finish or legitimately divert the quest → revisit → save, quit and reload. Verify a second legitimate choice/path persists distinct consequences, no hidden state leakage, and suggestions remain optional.
- [ ] The Dying Kingdom: separate launch, correct world/gear, initial meaningful interactions, save/reload, switch back to Stoneglass and confirm no contamination. Keep preview-only if the additional starter fails and its repair would expand scope; Stoneglass is the release minimum.
- [ ] Custom creator: ordinary default generation and one deliberately constrained custom world; review required decisions, exclusions (e.g. monsters/weapons when excluded), create a coherent hero, enter world, perform a supported action and reload. Invalid/unsupported requests fail visibly without replacing the active save.
- [ ] Verify desktop/mobile usability: action, menu, map, journal, inventory, scene text, error/recovery feedback, no critical clipping or blocking controls. Verify diagnostics can show the existing job/causal state and recovery evidence, not introduce a new diagnostics product.

**Exit:** actual Stoneglass journey and creator flow pass, required controls accessible, save isolation intact, no release blocker. Record Dying Kingdom status and leave other previews disabled. Offline narrative fixtures demonstrate functionality, not live narrative quality.

### F3 — NOESIS release decision (DND-089/090)

- [ ] Rerun F1 after any F2 fixes; reconcile DND-086–090 ticket and backlog status with actual evidence (DND-088 expansion stays deferred). Update architecture docs only where behavior changed.
- [ ] Prepare a short friend-facing launch/continue guide, known issue list, preview status, backup/restore procedure, configuration checklist without secrets, and human playtest rubric (readability, believable inhabitants, consequence consistency, going off-script, visual coherence and latency).
- [ ] Record offline release candidate status and checkpoint. Owner decides whether to authorize live narration and/or remote friend access, with provider/cost uncertainty and privacy constraints stated first. No new networking system is a release requirement. If not performed, label these validations **not run**, and do not claim live/friend-ready quality was proven.

**Exit:** offline release candidate checkpoint plus release checklist and owner decision (ship/offline only, optional live test, or hold for a named blocker). Once accepted, no further NOESIS development in this plan. Live playtest findings can reopen only a reproducible release blocker with owner approval. The research phase is not a release dependency.

### F4 — Research on the frozen NOESIS implementation (MSR precursor)

Purpose: test which existing mechanisms produce autonomous, coherent consequences; do not attempt to prove a general simulator or human-like cognition. Use the production action/tick and governance contracts with isolated fixtures, deterministic offline doubles, seeded initial conditions, policy configuration pinned per run and explicit time advancement. No external APIs or production runtime modifications for research. Keep the harness under tests/scripts and outputs under research reports; do not build an experiment UI or new engine.

Pre-register fixed inputs, seeds (101, 202, 303), 24-hour simulated horizon, explicit 60-minute steps, exact fixture configuration, baseline/governed switches, measures, failure criteria and output schema before evaluating. Verify actual time/tick limits; if the existing runtime cannot execute that schedule honestly, report the actual supported horizon and agree any replacement before starting the matrix. Record all departures, including fixture interventions. Use matched initial state, seeds, time increments and deterministic responses; only the intended policy switch varies.

| Scenario | Controlled initial condition / intervention | What to measure |
|---|---|---|
| Peaceful control | Adequate resources; no scripted shock; same initial fixture as player intervention | Baseline activity, idle/pulse artifacts, stability, false conflict |
| Resource scarcity | Seeded local shortage, matched protected population | Resource and population trajectories, actor response, grounded downstream evidence |
| Faction competition | Competing feasible goals for limited existing resources | Operations, costs, conflicts and relationships that actually resolve under supported mechanics |
| Environmental disruption | Supported scheduled event or explicit fixture state perturbation, documented separately | Situated witnesses, causal propagation, contextual responses; don't claim descriptive flood text mutates mechanics |
| Player intervention | Same fixture as peaceful control, with one fixed supported player action substituted for the matched wait at a predefined time; keep actual elapsed time matched where supported | Canonical before/after, persistence, downstream differences vs peaceful control for same seed/policy; if time cannot be matched, report confounding and label comparison descriptive |

- [ ] Run a two-seed small smoke subset (as part of the matrix) to verify isolation, events, timing, trace volume and practical wall-clock cost. If unexpectedly slow, stop and agree a reduced horizon or matrix before running everything.
- [ ] Five scenarios × two existing policy configurations × three seeds = 30 runs. Baseline/governed definitions must match actual supported switches. An absence of differences is a valid result; fixtures must not script desired emergent outcomes.
- [ ] Maximum 6 additional matched causal-distribution ablation runs (two relevant scenarios × three seeds), only if an isolated test-double intervention cleanly suppresses routing without changing canonical ticks, schedule or unrelated domains. Compare with the corresponding matrix arm. No new production switch; if invalid, report unavailable instead.
- [ ] Up to 4 exact replay checks against representative completed runs. **Hard cap: 40 completed measurement runs**, zero live calls and no extension to 72-hour or longer horizons without owner approval. Failed attempts and their reasons are logged; no endless reruns, no cherry-picking seeds. Stop on integrity failures and classify whether a release blocker actually exists; otherwise hand off as MSR findings.

**Required measurements:** canonical state changes and resource trajectories; count and depth of real parent-linked causal chains; cross-domain edges (not mere co-occurrence); grounded story threads and irrelevant pulse artifacts; local vs remote/private recipient correctness; actor/faction actions and diversity; pending jobs/facts and retries; duplicate IDs, invalid proposals, budget/depth violations and replay hashes; wall-clock runtime. Quantitative metrics are proxies, not proof of subjective narrative quality. Separate events triggered directly by fixtures from endogenous effects, and deterministic policy from live model claims. Compare policy pairs per seed, not just pooled totals. Report null/negative results and confounds.

**Exit:** all feasible preregistered runs accounted for as pass/fail/not run with reasons, per-run outputs plus a concise comparative report and MSR implications. No requirement that hypotheses succeed. A failed hypothesis does not trigger a new NOESIS subsystem.

### F5 — MSR handoff and stop

- [ ] Produce an indexed research handoff under `docs/msr/` linking source checkpoint, exact reproduction commands, scenario specs, raw outputs or their local paths, report, hypotheses/statuses, open questions and a diagram of what belongs to NOESIS vs MSR.
- [ ] Classify findings: supported under tested conditions, contradicted, inconclusive, or untested. Document transferable contracts and test cases, game-specific assumptions, and candidates for reuse with dependencies and known limits. Distinguish observed behavior from proposals.
- [ ] Compare findings against existing MSR specification and MSR-001–023 backlog. Propose revisions with justification; do not silently replace theories or copy production modules wholesale. Preserve NOESIS history and leave its runtime independent.
- [ ] Close the NOESIS finish plan with a final evidence ledger: completed gates, deferred features, known issues, release status and research limitations. No additional phases or tickets automatically created. Owner explicitly chooses when to initialize `E:\ai\msr` and what to implement there.

**Exit:** research package and stable NOESIS checkpoint; STOP. No MSR runtime initialization, cross-repo refactor, rollback or adapter in this plan.

## 3. Evidence and progress discipline

| Gate | Current status | Main evidence destination |
|---|---|---|
| F0 | Complete | [Checkpoint report](reports/noesis-f0-checkpoint.md), `b1c0a9b` |
| F1 | Complete; 170/170 | [Release verification](reports/noesis-release-verification.md), `eea4f8f` tested, `560f794` report |
| F2 | Complete; CSS fixes, targeted tests and real-UI journeys | Same report; `8df43b0`, `b26abef` |
| F3 | Closed; offline RC, approved full-rerun waiver after CSS-only changes | Same report, [launch guide](noesis-launch-guide.md), `4b04195` |
| F4 | Open; three-hour pilot completed, no superiority demonstrated | `docs/reports/noesis-msr-experiments.md` (to create) |
| F5 | Open; existing MSR specification preserved | `docs/msr/` research handoff index (to create) |

At each gate report the accepted revision and exact commands/results, what was not tested, blockers and next gate. Do not move on merely because code exists or isolated helpers import. Stop if a required criterion cannot be met without broadening scope. This plan changes only by explicit owner decision, not because a new idea appears during implementation.
