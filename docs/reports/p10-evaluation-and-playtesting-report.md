# P10 Evaluation and Playtesting Report (DND-060 – DND-062)

- **Date:** 2026-12-27 (updated after end-to-end governance integration audit)
- **Section:** P10 Evaluation and Playtesting (`DND-060` through `DND-062`)
- **Status:** Complete offline — **19/19** P6–P10 + API integration tests passed (`0` live model calls). Live-model playtesting remains **opt-in and unexecuted** pending explicit cost approval.

## Integration Audit Fixes Applied (2026-12-27)

1. **Live gameplay API hooks (`src/api/v2_routes.py`):** Added async `_run_governance_after_commit(...)` wired into `POST /dm/turn/stream`, `POST /travel`, `POST /world/wait`, and `POST /encounters/resolve` (duplicates skipped cleanly).
2. **Async-native MAR execution (`src/core/governance/integration.py`):** Added `submit_via_mar_async()` and `dispatch_committed_event_async()` so FastAPI async routes invoke MAR's `ToolBus` natively without nested `asyncio.run()` errors.
3. **Autonomous scheduler-driven dispatch (`integration.py`):** `dispatch_committed_event()` routes every committed event through `BoundedEventDispatcher` → `_propose_for_job()` → MAR `ToolBus` → `WorldTransactionGateway` → `ProjectionOutboxProcessor`. `run_showcase_branch()` no longer uses scripted agent proposals.
4. **Deterministic scheduler tie-breaking (`src/core/governance/scheduler.py`):** Replaced random UUID `job_id` tie-breaking with deterministic `(-effective_priority, role, agent_id, event_id)` ordering.
5. **Global shadow mode fix (`src/core/governance/switches.py`):** Global `mode="shadow"` now caps both `active` and `deterministic` domain modes to `shadow`, guaranteeing zero mutations and zero projections.
6. **Genuine ablation switches (`evaluation.py`):** Verified that every switch disables its real mechanism (`shadow`, `no_domain_coordination`, `no_subjective_knowledge`, `no_adaptive_activation`).

## Top-Down Ablation Results (DND-061)

- **Seed:** `2026`
- **Config hash:** `57b3a65d5169d44d3633ea0020999d7d5f324413588c0be6b36f671eca0b0a9b`
- **Total live model calls:** `0`

| Configuration | Committed | Rejected | Shadow Logged | Unauth Mutations | Div Quest | Div Faction | Subj Claims | Omniscient | Mara Tier (Ally) | Projected |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `full` | 12 | 3 | 0 | 0 | true | true | 3 | 0 | `active` | 6 |
| `deterministic_only` | 12 | 3 | 0 | 0 | true | true | 3 | 0 | `active` | 6 |
| `shadow` | 0 | 0 | 24 | 0 | false | false | 3 | 0 | `null` | 0 |
| `no_domain_coordination` | 0 | 0 | 0 | 0 | false | false | 3 | 0 | `active` | 0 |
| `no_subjective_knowledge` | 12 | 3 | 0 | 0 | true | false | 0 | 8 | `active` | 6 |
| `no_adaptive_activation` | 12 | 3 | 0 | 0 | true | false | 3 | 0 | `background` | 6 |

## Verification Commands & Results

- `e:\ai\dnd\.venv\Scripts\python.exe -m pytest tests/test_p6_agent_governance.py tests/test_p7_domain_agents.py tests/test_p8_individual_intelligence.py tests/test_p9_emergent_integration.py tests/test_p10_evaluation_and_ablations.py tests/test_governance_api_integration.py -v --tb=short --basetemp e:\ai\dnd\.pytest_tmp_final`
  - **Result:** `19 passed, 1 warning` (live model calls: `0`).

## Exact Remaining Gaps
- Live LLM playtest quality, latency, and dollar cost remain **unexecuted** (`enable_llm_reasoning=False`).
- `POST /dm/turn/stream` was wired with `_run_governance_after_commit(...)` but not exercised end-to-end with a mocked SSE stream inside `test_governance_api_integration.py`.
- `use_creative_jurisdiction` is exposed on `GovernanceSwitches` and enforced in `CreativeJurisdictionGuard`, but not yet triggered automatically during `/emergence/materialize`.
- `POST /scene/interact` (Stoneglass object clicks) does not yet emit events into `_run_governance_after_commit(...)`.
- Dual-database atomicity between `dnd_state.db` and `kgk.db` intentionally uses the durable idempotent outbox rather than distributed locking.
