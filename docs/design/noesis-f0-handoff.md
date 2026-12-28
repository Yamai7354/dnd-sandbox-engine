# F0 — Architecture freeze and reproducible checkpoint (Antigravity handoff)

**Date:** 2026-12-28 | **Status:** Ready for handoff; not executed.
**Repository:** `E:\ai\dnd` | **Gate:** F0 only | **Priority:** Release prerequisite
**Parent plan:** [NOESIS finish plan and MSR handoff](../noesis-finish-plan.md)

## Agent assignment

Preserve the existing NOESIS implementation and planning documents in a coherent local Git checkpoint, inventory the current evidence and outstanding limitations, and stop. This is a verification and version-control assignment, not a coding phase. Read the parent finish plan before acting. The owner will separately authorize F1 and any push/merge. Do not reinterpret the previous research work as permission to develop MSR.

### F0-01 — Establish the baseline

- [ ] Select `E:\ai\dnd`; read any applicable project/agent instructions. Inspect repository status, current branch, HEAD, upstream tracking, worktree and staging area. Expected at handoff: `master`, `d3fb707 feat: integrate Noesis gameplay systems and update architecture`, tracking `origin/master`; no staged changes. The upstream tracking ref is a local observation, not a fresh remote query.
- [ ] Compare the worktree and untracked files with the inventory below. Review the actual diffs and new files, including their imports, persistence boundaries and test intent. Do not assume every change belongs to F0 because a filename appears here.
- [ ] If another agent or owner has changed the baseline or staged files, preserve the new work, re-evaluate the inventory and ask about ambiguous ownership before staging. Do not reset, stash, overwrite or switch branches to manufacture a clean worktree.

Read-only starting commands (PowerShell):

```powershell
Set-Location -LiteralPath 'E:\ai\dnd'
git rev-parse --show-toplevel
git branch -vv
git rev-parse HEAD
git status --short --untracked-files=normal
git diff --cached --name-status
git diff --stat
git diff --name-status
git diff --check
```

Capture the baseline SHA and review the changed source/docs and files identified below. Capture the baseline metadata for excluded files (status/path, optionally SHA-256 of `start.bat` and the backup if accessible); do not open secrets or assume that a running live database will remain byte-identical.

### F0-02 — Review intended checkpoint contents

The current changes are one integrated checkpoint: durable postcommit recovery, causal event distribution, existing diagnostics and verification evidence, and the release/research scope documents. Do not try to extract or reorder intertwined runtime changes into MSR.

| Area | Candidate paths (review before staging) |
|---|---|
| API and core | `src/api/v2_routes.py`, `src/core/architecture_observer.py`, `src/core/ecology.py`, `src/core/living_world.py`, `src/core/memory/hub.py` |
| Governance | `src/core/governance/domain_agents.py`, `gateway.py`, `integration.py`, `scheduler.py` (all under that directory) |
| New runtime modules | `src/core/causal_events.py`, `src/core/governance/causal_distribution.py`, `src/core/postcommit.py` |
| Existing diagnostics UI | `client/src/components/ArchitectureInspector.jsx` |
| New focused tests | `tests/test_causal_distribution.py`, `tests/test_emergent_simulation_pilot.py`, `tests/test_postcommit_recovery.py` |
| Documentation | `README.md`, `docs/README.md`, `docs/agent-governance.md`, `docs/architecture.md`, `docs/diagnostics-and-analytics.md`, `docs/living-world-runtime.md`, `docs/player-action-resolution.md`, `docs/sandbox-readiness.md`, `docs/causal-event-distribution.md`, `docs/postcommit-runtime.md` |
| Existing evidence | `docs/reports/causal-event-distribution.md`, `docs/reports/emergent-simulation-pilot.md`, `docs/reports/postcommit-recovery.md` |
| Freeze and planning | `docs/noesis-finish-plan.md`, `docs/design/noesis-f0-handoff.md`, `docs/noesis-fantasy-roadmap.md`, `docs/tickets/README.md`, `docs/msr/README.md` |

**Exclude and preserve:**

- `start.bat` has a separate local change: automatically force-stops a listener on the configured port and adds a graceful-shutdown timeout. This was not part of the causal/recovery work. Do not run it, stage it, revert it, or decide its fate in F0; flag it for owner review.
- All `.pytest_*` directories, `dnd_state.db.bak_before_slot_clear`, all live/runtime DBs, `.env`, credentials, generated caches, logs, build output and unrelated new edits. Leave them in place. Do not add ignore rules just to hide them without a separate decision.
- No sibling projects (`E:\ai\msr`, CRS, MAR, KGK, MCR, MAP), services, or configuration files.

**Review criteria:** no secrets, production data, caches or excluded edits in the intended patch; new modules and tests actually included; architecture documentation matches the implementation at this checkpoint. If review finds a defect, write it down without fixing code in F0. If it prevents a coherent checkpoint (e.g. unintended changes or exposed secrets), stop for the owner instead of committing or broadening scope.

### F0-03 — Selective stage and commit

Only after the file/hunk ownership review is complete, use the explicit manifest below. If an item is now already committed, mixed with unrelated edits, or no longer belongs, revise the manifest after review; don't blindly run it. If there are existing staged user changes, stop before modifying the index. Do not use `git add .`, `git add -A`, blanket staging, `git commit -a`, destructive cleanup, rebase or force operations.

```powershell
$paths = @(
    'src/api/v2_routes.py'
    'src/core/architecture_observer.py'
    'src/core/ecology.py'
    'src/core/living_world.py'
    'src/core/memory/hub.py'
    'src/core/governance/domain_agents.py'
    'src/core/governance/gateway.py'
    'src/core/governance/integration.py'
    'src/core/governance/scheduler.py'
    'src/core/causal_events.py'
    'src/core/governance/causal_distribution.py'
    'src/core/postcommit.py'
    'client/src/components/ArchitectureInspector.jsx'
    'tests/test_causal_distribution.py'
    'tests/test_emergent_simulation_pilot.py'
    'tests/test_postcommit_recovery.py'
    'README.md'
    'docs/README.md'
    'docs/agent-governance.md'
    'docs/architecture.md'
    'docs/diagnostics-and-analytics.md'
    'docs/living-world-runtime.md'
    'docs/player-action-resolution.md'
    'docs/sandbox-readiness.md'
    'docs/causal-event-distribution.md'
    'docs/postcommit-runtime.md'
    'docs/reports/causal-event-distribution.md'
    'docs/reports/emergent-simulation-pilot.md'
    'docs/reports/postcommit-recovery.md'
    'docs/noesis-finish-plan.md'
    'docs/design/noesis-f0-handoff.md'
    'docs/noesis-fantasy-roadmap.md'
    'docs/tickets/README.md'
    'docs/msr/README.md'
)
git add -- @paths
if ($LASTEXITCODE -ne 0) { throw 'Selective staging failed; stop and report.' }
$staged = @(git diff --cached --name-only)
if ($LASTEXITCODE -ne 0) { throw 'Cannot enumerate staged files.' }
$unexpected = @($staged | Where-Object { $_ -notin $paths })
if ($unexpected.Count -gt 0) { throw "Unexpected staged paths: $($unexpected -join ', ')" }
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw 'Staged patch check failed; stop and report.' }
git diff --cached --stat
git diff --cached --name-status
```

Also verify every expected changed file was staged (an already-identical file is not an error but must be accounted for). Review the staged diff in full, including new files; perform a local secret/artifact check without printing any credential values. Check there is no `start.bat` hunk, DB, dotenv file, test cache or unrelated work in the index. If Git writes are denied, stop with the exact error; ask the owner to perform the checkpoint rather than bypass sandbox permissions.

After the checks, commit on the current authorized branch:

```powershell
git commit -m "feat(noesis): checkpoint durable recovery and causal distribution; freeze release scope"
if ($LASTEXITCODE -ne 0) { throw 'Checkpoint commit failed; stop and report.' }
$checkpoint = git rev-parse HEAD
git show --stat --oneline HEAD
git status --short --untracked-files=normal
git diff --cached --name-status
```

The checkpoint is local. Do not push, merge, fetch and integrate, tag a release, or otherwise publish without the owner's separate instruction. No clean-worktree requirement: unrelated local edits and caches must remain visible and intact. Verify that all intended source, tests and docs are committed and excluded files retain their original status/content as far as verified. Report the exact SHA, branch and changed path count.

### F0-04 — Record existing evidence without inventing verification

Read the source reports and record their evidence as historical reported results (not new F0 runs):

| Evidence | Existing reported result |
|---|---|
| [Durable recovery](../reports/postcommit-recovery.md) | Previous 28-regression selection passed; targeted fault/retry tests passed; final refinements were tested separately. |
| [Causal distribution](../reports/causal-event-distribution.md) | 27 broad isolated regressions passed; targeted selections passed, with overlaps; four distinct causal checks and updated pilot verified. |
| [Matched pilot](../reports/emergent-simulation-pilot.md) and updated causal report | Two offline worlds, three hourly steps each; after repair, 2 local witnesses, 1 flood thread, 2 actual scarcity threads, 0 synthetic wait threads and no pending jobs/facts per world. No demonstrated baseline/governed superiority. |
| Frontend build | Vite production build previously passed (1,756 modules); no latest actual browser QA. |

**F0's checks are Git/static provenance checks, not a new test campaign.** Do not start the app or `start.bat`, run pytest against unknown fixtures, call live LLMs, run causal experiments or start shared services. The full isolated suite, actual browser journey, live quality and broader emergence evaluation belong to later gates. Record as open: explicit/manual recovery, single-process semantics, turn-driven time, bounded causal depth, limitations of free-form action coverage and lack of long-horizon research validation. These are limitations, not F0 repair tasks.

### F0-05 — Handoff report and hard stop

Write `docs/reports/noesis-f0-checkpoint.md` with the following fields:

1. Date, status (`PASS`, `BLOCKED` or `PARTIAL`), initial branch/HEAD, exact implementation checkpoint SHA, tracking status (local or actually verified), and commit file inventory.
2. Actual commands and outcomes (include failures, no misleading success claims); static patch review results. Include evidence source links and which items were inherited rather than rerun.
3. Excluded local work and preservation check, including the separate `start.bat` change and backup/cache paths; confirm no app startup, DB write, live inference, external service change, sibling repo edit or MSR implementation was performed.
4. Existing limitations and outstanding DND-086, DND-089 and DND-090 release verification; DND-087 contingent second starter; DND-088 preview expansion deferred.
5. F0 gate checklist, outstanding blockers, next action (F1 after owner authorization), and no further feature development.

If possible, commit only the new report in a second docs-only commit (`docs(noesis): record F0 checkpoint and freeze evidence`) after checking its staged contents. The report records the first checkpoint SHA; provide both final HEAD and checkpoint SHA in the handoff message. If reporting cannot be committed, report its local path and why. Do not alter historical ticket completion or mark release gates done.

## F0 acceptance checklist

- [ ] Baseline and ownership checked; excluded files preserved.
- [ ] All reviewed implementation, tests, evidence and freeze plan committed, exact SHA recorded.
- [ ] No unexpected files in commits; static patch check passed; no forbidden execution or new code.
- [ ] Historical evidence and unverified areas distinguished in report.
- [ ] No unresolved F0 checkpoint blocker; any later-phase defect documented without implementation.
- [ ] F0 report delivered; no claim that F1 or NOESIS release has passed.

**Stop after F0.** Do not begin F1, implement repairs, run research, modify MSR, or request a new phase simply because there is time remaining. Return an evidence-based report to the owner for review.
