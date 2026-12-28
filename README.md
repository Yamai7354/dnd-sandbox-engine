# NOESIS — Fantasy sandbox RPG

A text-first, AI-driven RPG with an offline-verified release candidate: create a world, play a character, take
free-form actions, resolve risks with rules and dice, and influence persistent
locations, factions and threats. The current build is a turn-driven narrative
sandbox with bounded autonomous inhabitants, ecology and factions. Simulation advances on game actions or explicit wait, not wall-clock time.

## Start here

- [Launch guide and known issues](docs/noesis-launch-guide.md)
- [Release architecture atlas](docs/release-architecture-atlas.md)
- [Release verification](docs/reports/noesis-release-verification.md)
- [NOESIS finish plan and MSR research handoff](docs/noesis-finish-plan.md) - closed product gates and bounded research scope.
- [Documentation index](docs/README.md)
- [Current architecture and turn sequence](docs/architecture.md)
- [Unified player actions](docs/player-action-resolution.md)
- [Living world runtime](docs/living-world-runtime.md)
- [Durable postcommit execution](docs/postcommit-runtime.md)
- [Causal event distribution](docs/causal-event-distribution.md)
- [Repository and API map](docs/repository-map.md)
- [Historical sandbox readiness and proposed direction](docs/sandbox-readiness.md)
- [Implementation backlog](docs/tickets/README.md)
- [World Genesis & Emergence](docs/world-genesis.md)

Run `start.bat` on Windows from this checkout. It builds the React client,
checks shared services, optionally opens the configured tunnel and launches
FastAPI on port 8001. See [launch guide](docs/noesis-launch-guide.md) for local-only binding and tunnel settings. The standard launcher is not the offline test harness and may call configured external services. Keep `.env` private.

**Testing caution:** some API tests instantiate the default application. Do not run those against an active campaign; isolate all stores and mock services as described in the release report.

The earlier [audit](AUDIT_REPORT.md) describes the retired v1 architecture;
use the current docs for v2 implementation decisions.
