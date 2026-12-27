# CLAUDE.md

Reference guide for working in E:/ai/dnd.

Current source baseline and architecture: [docs/README.md](docs/README.md).
This is a local-first, turn-driven narrative sandbox prototype: React/Vite
Play/Rules/Dice UI, FastAPI streaming DM, MAR context assembly, KGK durable
memory, optional Qdrant and local inference, configurable story/helper models.
Do not assume the standalone mechanics are all integrated or that autonomous
NPCs or multiplayer world simulation already exist.

## Navigation

- [Architecture, turn flow and persistence](docs/architecture.md)
- [Repository and API map](docs/repository-map.md)
- [Knowledge graph and viewer](docs/kg-contracts.md)
- [Memory admission & recall](docs/memory-and-admission.md)
- [Story Director](docs/story-director.md)
- [World generation and rules](docs/world-generator-and-rules.md)
- [Known implementation gaps and proposed sandbox milestones](docs/sandbox-readiness.md)
- [Implementation tickets and dependency order](docs/tickets/README.md)
- [World Genesis & Emergence approved direction](docs/world-genesis.md)

## Running & constraints

- Run start.bat to build the client and launch API :8001. CRS :8000 is
  separate; the Vite development proxy currently needs correction.
- Python via uv; requirements declare Python >=3.11. Do not start/stop or
  modify sibling CRS, MAR or KGK repos/services as part of this project.
- Local inference defaults in start.bat: Decision :8090, embedding :8801,
  reranker :8804, Qdrant :6335. Do not assume online status.
- ModelRouter supports configurable voice/helper cloud models and legacy
  local profiles. Never print .env or API keys. No live model calls without
  a task requiring them. Speech defaults off.
- CampaignMemoryHub is the trusted bare KGK owner; only dnd: namespaces
  and dnd_ collections are allowed. Do not touch sibling collections.
- Runtime DB is currently hardcoded to E:/ai/dnd/dnd_state.db. KG storage
  uses DND_DATA_DIR and configured campaign/world IDs. Do not run live API
  tests or destructive reset/seeding against existing campaigns implicitly.
- Private Director notes and KG debug viewer must not be confused with
  player-facing discovery; the current invite checks are incomplete.
- Raw datasets are gitignored; keep large character datasets out of KGK
  and Qdrant. No Neo4j/MGL/Obsidian requirement for the current v2 path.
