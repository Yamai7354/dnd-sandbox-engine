# Documentation Index

Current integration reviewed 2026-12-28. Historical guides and phase reports retain their original baselines; the current architecture, action and living-world guides supersede older runtime diagrams. Offline evidence is not a live inference demonstration.

| Guide | Contents |
| --- | --- |
| [NOESIS finish plan](noesis-finish-plan.md) | Proposed fixed release gates, bounded offline MSR precursor experiments, and stop conditions |
| [F0 Antigravity handoff](design/noesis-f0-handoff.md) | Architecture freeze, selective checkpoint inventory, historical evidence and acceptance gate |
| [Causal event distribution](causal-event-distribution.md) | Actual event delivery, situated recipients, depth and shared budget; [verification](reports/causal-event-distribution.md) |
| [Durable postcommit execution](postcommit-runtime.md) | Atomic job staging, batch/proposal recovery and diagnostics |
| [Emergent simulation pilot](reports/emergent-simulation-pilot.md) | Matched baseline/governed world experiment and observed event propagation gap |
| [Unified player action resolution](player-action-resolution.md) | Chat and structured mechanics, route validation, receipts, diagrams |
| [Living world runtime](living-world-runtime.md) | Time, authority, population-to-individual lifecycle, diagrams |
| [Fantasy roadmap](noesis-fantasy-roadmap.md) | P11-P16 and release work |
| [Deferred MSR design](msr/README.md) | Separate proposed runtime; not implemented |
| [Architecture](architecture.md) | System, turn sequence, state ownership, runtime services |
| [Repository map](repository-map.md) | Source modules, frontend, every mounted API group, tests |
| [Knowledge graph](kg-contracts.md) | Contracts, catalog, projection and viewer |
| [Memory and admission](memory-and-admission.md) | Recall, episode promotion and compaction |
| [Story Director](story-director.md) | Genesis, private context, faction changes and clocks |
| [World generation and rules](world-generator-and-rules.md) | Genre, characters, rulesets and mechanics |
| [Sandbox readiness](sandbox-readiness.md) | Implemented vs partial vs proposed; path from chat to game |
| [Implementation backlog](tickets/README.md) | 22 ordered local tickets, dependencies, acceptance tests and showcase gates |
| [World Genesis & Emergence](world-genesis.md) | Hierarchical generation, compiler, history and subjective NPC knowledge |
| [NOESIS Asset Workshop](artwork-workshop.md) | Local artwork, discovery-safe prompts, manual imports, reusable image library and scene display |
| [NOESIS launch flow](noesis-launch-flow.md) | Main menu, adventure selection, isolated world launch and resume |
| [Stoneglass opening](stoneglass-opening.md) | Interactive scene, physical clues, merchant, creature encounter, branch resolution and artwork |
| [Agent governance](agent-governance.md) | P6–P10 contracts, MAR/KGK integration, bounded scheduling, cognition, and ablations |
| [Diagnostics & analytics](diagnostics-and-analytics.md) | Hidden diagnostics page, trace anchors, `data/diagnostics.db`, and time-series charts |

## Running

- `start.bat`: build client, probe services, optionally start tunnel, run API.
- `cd client; npm run build`: frontend build.
- `uv run --no-sync python scripts/seed_kg.py --dry-run`: catalog preview.
- `uv run --no-sync python scripts/seed_kg.py --fetch-srd`: explicit catalog download/seed; not needed for documentation.

**Caution:** the full pytest suite includes tests importing the actual FastAPI
app, which creates the runtime DB at `E:/ai/dnd/dnd_state.db`. Isolate the
database and KG/vector services before running those tests. Also, the Vite
development proxy currently targets 8000, not this project's 8001.
Do not start sibling services or run live calls just to inspect the repo.
Local datasets in `docs/datasets/` are ignored by Git.

The root `AUDIT_REPORT.md` is historical v1 material, not current evidence.
