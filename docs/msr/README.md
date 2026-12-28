# Modular Simulation Runtime (MSR) — design handoff

**Status:** DEFERRED — independent research project; source audit completed 2026-12-27. No MSR implementation authorized until NOESIS is finished and the owner restarts it.

The [NOESIS finish plan](../noesis-finish-plan.md) specifies a bounded offline research pass on the existing game after its release decision, with results to inform this design. NOESIS F3 closed at `4b04195`; see the [frozen release atlas](../release-architecture-atlas.md) for the source architecture and evidence index. F4 has not started. This does not authorize runtime extraction, MSR implementation or NOESIS integration.

MSR gives agents a bounded artificial environment to inhabit. Its primary purpose is to compile and enforce executable environmental laws, resolve actions, advance simulation time and record authoritative consequences. It is not a game, cognition engine, graph database, or agent orchestrator.

## Read in order

1. [Source audit and ownership boundaries](audit.md) — evidence from NOESIS, MAR, KGK, MCR and MAP; existing mechanisms and limitations.
2. [Architecture and implementation specification](architecture.md) — proposed contracts, deterministic execution, constitutional compilation, creation, amendment and integration.
3. [Implementation backlog and Gemini handoff](tickets.md) — phased, testable work, acceptance gates, and build instructions. Individual MSR-001 through MSR-023 files are in `tickets/`.

## Decision to confirm

Proposed destination: `E:\ai\msr` as a new independent Python project, package `msr`. This design bundle lives in the existing NOESIS repository because NOESIS was the source-audit reference and this workspace is writable. Copy this documentation bundle to the new project directory for safekeeping. Do not initialize a runtime or start implementation until explicitly requested. The project name and precise contracts are proposals, not implemented facts.

**First success:** one unchanged runtime executes a minimal agent-testing environment, a domestic routine simulation and a bounded autonomous environment with manual, stepped and real-time clock drivers; it records real-time inputs for deterministic replay. No LLM or sibling imports, explicit disabled/unsupported mechanics, dependency-validated module switches, no unauthorized state mutation. NOESIS integration is explicitly out of scope; future adapters only if separately justified.
