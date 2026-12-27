# P10 Evaluation and Playtesting Report (DND-060 – DND-062)

- **Date:** 2026-12-27
- **Section:** P10 Evaluation and Playtesting (`DND-060` through `DND-062`)
- **Status:** Complete offline — **1/1** P10 deterministic ablation test passed (`0` live model calls). Live-model playtesting remains **opt-in and unexecuted** pending explicit cost approval.

## Top-Down Ablation Results (DND-061)

Command:
```powershell
$env:PYTHONPATH="e:\ai\dnd\src"; e:\ai\dnd\.venv\Scripts\python.exe -c "import json; from core.governance.evaluation import run_ablation_suite; print(json.dumps(run_ablation_suite(seed=2026), indent=2))"
```

- **Seed:** `2026`
- **Config hash:** `00fa710717b05a522f3c9a07074848b0ac516cad00ae9fad6a4263b9e1000101`
- **Total live model calls:** `0`

| Configuration | Valid Actions | Unauth Mutations | Divergent Quest | Divergent Faction | Private Quest Hidden | Mara Tier (Ally) | Leakage | Tool Calls |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `full` | 3 | 0 | true | true | true | `active` | false | 6 |
| `deterministic_only` | 3 | 0 | true | true | true | `active` | false | 6 |
| `no_domain_coordination` | 3 | 0 | true | true | true | `active` | false | 6 |
| `no_subjective_knowledge` | 3 | 0 | true | true | true | `background` | false | 6 |
| `no_adaptive_activation` | 3 | 0 | true | true | true | `background` | false | 6 |

Interpretation: Results confirm deterministic structural separation (authority gates hold under every switch combination, disabling subjective knowledge or adaptive activation lowers Mara's activation tier from `active` to `background`, and player-safe projections hide undiscovered quests). They are **not** evidence of emergent consciousness or live-LLM effectiveness.

## Opt-In Live Playtest Handoff (DND-062)

### Launch & Test Commands
- Offline full suite:
  `e:\ai\dnd\.venv\Scripts\python.exe -m pytest -q --tb=short --basetemp e:\ai\dnd\.pytest_tmp_all`
- Ablation suite:
  `$env:PYTHONPATH="e:\ai\dnd\src"; e:\ai\dnd\.venv\Scripts\python.exe -c "import json; from core.governance.evaluation import run_ablation_suite; print(json.dumps(run_ablation_suite(seed=2026), indent=2))"`
- Check/update switches via API (when `start.bat` is running): `GET /api/v2/governance/status`, `POST /api/v2/governance/switches`

### Estimated Live Inference Cost (Before Enabling `enable_llm_reasoning=true`)
- **Unknown** until exact configured provider/model pricing and turn length are selected for the playtest session.
- Rough planning envelope: with default cap `max_calls_per_turn=8` and `max_tokens_per_turn=8000`, a 10-turn playtest is capped at ≤80 calls / ≤80,000 tokens. Do **not** enable `enable_llm_reasoning` until pricing is confirmed and approved.
- Rollback/disable procedure: set `{"mode": "disabled"}` via `POST /api/v2/governance/switches` (preserves legacy behavior and leaves existing campaigns intact).

### Human Playtest Rubric
1. Narrative readability and strict grounding in player-observable facts.
2. Believable independent NPC/creature behavior without leaking hidden secrets.
3. Coherent evolving quests and competing faction operations across save/resume.
4. Visible failure/rejection feedback when actions or resources are invalid.
5. Turn latency within acceptable interactive bounds.

### Unverified Items
- Live LLM reasoning quality, latency, and actual dollar cost (not run).
- Base-model novel-fact leakage tests under real cloud/local models (not run).
- KGK derived-knowledge lineage cascade invalidation was implemented as a follow-up in `../kgk` (`retraction/lineage.py`, `6/6` lineage + `27/27` regression tests green).
