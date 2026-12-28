# Documentation Index

Current integration reviewed against frozen F3 checkpoint `4b04195` on 2026-12-28. F0-F3 are closed as an offline-verified release candidate; F4/F5 are future research/handoff gates. Historical guides and phase reports retain their original baselines. Offline evidence is not a live inference demonstration.

| Guide | Contents |
| --- | --- |
| [Release architecture atlas](release-architecture-atlas.md) | Current integrated map, player surface, feature-to-evidence index and NOESIS/MSR boundary |
| [NOESIS launch guide](noesis-launch-guide.md) | Local launch, configuration, save backup, known issues and optional playtest rubric |
| [Release verification](reports/noesis-release-verification.md) | F1-F3 evidence and offline RC decision |
| [NOESIS finish plan](noesis-finish-plan.md) | Closed product gates, bounded offline MSR precursor experiments and stop conditions |
| [Guided world creation](guided-world-creation.md) | Draft hash, review and launch, exclusions, world-aware heroes |
| [Session persistence](session-persistence.md) | World identity, resume vs restore, snapshot contracts and branch recovery |
| [Content authoring](content-authoring.md) | Catalog/template/instance ownership, author grants, preview/apply and switches |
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
| [Implementation backlog](tickets/README.md) | DND-001–090 historical implementation and release status, dependencies and acceptance criteria |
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

**Caution:** importing `create_app` is lazy, but instantiating the default FastAPI app can open the runtime DB. Isolate the database, catalog, diagnostics and KG/vector services before running tests; see the F1 report for settings. The Vite development proxy defaults to port 8001 and can be overridden with `DND_APP_PORT` or `DND_API_TARGET`.
Do not start sibling services or run live calls just to inspect the repo.
Local datasets in `docs/datasets/` are ignored by Git.

The root `AUDIT_REPORT.md` is historical v1 material, not current evidence.
