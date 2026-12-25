# Documentation Index

Reference docs for the D&D Sandbox v2 engine (`e:\ai\dnd`).

## Core Guides

- **[architecture.md](architecture.md)** — Full system map, services/ports,
  turn cycle, MAR `ContextPipeline`, and isolation guarantees.
- **[kg-contracts.md](kg-contracts.md)** — Hub-and-spoke knowledge graph
  schema, `dnd:` namespace rules, dataset compatibility, third-party switch,
  and seeding commands.
- **[memory-and-admission.md](memory-and-admission.md)** — Three-state memory
  embedding contracts (`CONTENT` / `EXPERIENCE` / `PERSPECTIVE`), staged
  `propose → commit` admission, WAL mode, and non-destructive compaction.
- **[story-director.md](story-director.md)** — Session Zero Genesis Pass,
  private DM notebook injection, reflection, compaction, and off-screen
  clock-ticking loop.
- **[world-generator-and-rules.md](world-generator-and-rules.md)** —
  Genre-agnostic World Generator, declarative `RuleSet` presets/patches,
  semantic World Lorebook, and Decision-gated rule flexibility.

## Quickstart

```powershell
# Start frontend build + read-only service checks + FastAPI on :8001
.\start.bat

# Run the full test suite
uv run --no-sync pytest tests -q

# Seed the core catalog graph (strict SRD + local CSVs; idempotent)
uv run --no-sync python scripts/seed_kg.py --fetch-srd
```

Raw external datasets live locally under `docs/datasets/` and are gitignored
(`*.csv`, `*.tsv`, `srd/`).
