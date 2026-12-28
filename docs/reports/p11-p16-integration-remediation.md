# P11–P16 Integration Remediation

Date: 2026-12-27

This report supplements, rather than replaces, the original phase implementation reports. The acceptance gate is integration and observable behavior, not standalone helper tests. All 28 formerly Done tickets are reopened conservatively as In progress; individual acceptance items need evidence before closure.

## Implemented

- DND-064/065/067: exclusions prune baseline templates, instances, actor references and merchant listings; catalog-selected weapon/creature templates replace default counterparts; catalog origin properties and versions and compiled world-local template/instance snapshots persist. Legacy uncatalogued generation remains supported. The migration-copy regression no longer assumes every curated entry is new.
- DND-068–072: scoped creation drafts are reachable through `/api/v2/creation/drafts`, version/hash-checked edits and lore import, deterministic reviewed world preview, saved blueprint pinning, species/profession choice and hero validation; the WorldCreatorPanel calls the actual workflow. The launch writes compiled runtime and hero inventory before switching active scope. Explicit biome, settlement and faction labels affect generated canon. New hero gear comes from compiled templates.
- DND-073–077: compiled creature habitats seed saved population state; deterministic world time advances ecology; Stoneglass creature response uses the policy and retreats at low HP. A finite-stock authored trail-wrap crafting loop learns a recipe at Lantern Market, purchases materials and tools, consumes actual proven inventory and advances time through the ordinary scene transaction. Duplicate requests and capacity failures use existing scene receipts/rollback. Existing combat victory XP is preserved if a creature retreats.
- DND-078/079: established fact changes and historical supersession require an exact, resolved branch-scoped event effect; bogus, unrelated, pending and reused event IDs fail. The materialization route no longer bypasses integrity on an ablation switch; guard writes share its transaction. Direct local-host item-author preview/apply uses a scoped grant, checked revision/hash and constraint validation; creates world-local templates, not player inventory.
- DND-080: actual governance update endpoint uses the manifest validator, returns current hash, checks stale revisions and dependencies, saves manifest and includes it in save payloads. Existing simple updates remain supported.
- DND-081–084: ambient toggle mounted, actual opt-in play/pause when a local source is supplied; no source means silence. No audio or art assets generated. Nearby panels render dynamic quest labels and merchant/crafting interactions.
- DND-087/088: actual launch resolves selected starter, correct scoped ID, starter gear, initial NPC and goal. Dying Kingdom no longer retains Stoneglass gear, and compiled worlds can use the shared nearby NPC/trade interaction path. Unfinished previews stay gated.

## Verification so far

- New integration suite `tests/test_p11_p16_integrated_acceptance.py`: 8 passed including second starter launch/talk/resume, guided creation and invalid/stale rejection, canon authorization, switch API, crafting, host-only item authoring, and ecology wait/retry; 1 existing Starlette deprecation warning (116.12s).
- P11/P12 after catalog replacement: 9 passed (60.34s).
- Broad 55-test run: 54 passed, 1 failed (243.13s), existing Starlette deprecation warning. The failure was the materialization API returning different jurisdiction labels on replay; changed response to stable `established`; follow-up P5 + integrated acceptance run: 14 passed (55.37s), 1 existing warning. The broad suite was not rerun in its entirety after that correction.
- Frontend `npm run build`: Vite 8.0.8, 1,753 modules, successful on final build (901ms).
- Final guided-draft regression after synchronizing reviewed magic constraints: 5 passed (16.88s), 1 existing warning.
- Browser automation attempted against isolated, offline mock backend on loopback; CLI blocked by Windows access denial creating `C:\Users\Randy\.agent-browser` socket directory. No screenshots or real desktop/mobile playthrough claimed.
- All API tests use isolated SQLite, memory/vector doubles and mock LLM. No live inference or remote exposure; no live save intentionally modified.

## Remaining acceptance gaps

- Rich adaptive questioning, full lore-to-mechanics mapping, reroll/unlock UX and manual custom hero concepts remain limited; the draft editor supports deterministic choices, not general freeform semantic reasoning.
- Ecology uses bounded per-template population and resource renewal, not a complete cross-species food web or globally competing economy. The authored crafting loop demonstrates one recipe; not a general recipe authoring interface. Existing worlds are not silently retrofitted with new authored stock.
- Item-authoring endpoint is a deliberately limited local-host slice. Full reviewed UI for NPCs/species/regions/factions and rule amendments, discovery of new authored templates and concurrent supersession/restore evaluation remain open.
- Inherited template snapshots persist, but full runtime instance tracking across all purchase/equip/transfer actions and asset inheritance are not demonstrated by these checks.
- P15 accessibility, mobile and desktop visual QA, voice/ambient interaction, live narration, and full browser-driven playthrough remain unverified. Original/authorized ambient track files are not configured.
- P16 additional starter generic interaction path is verified by API, but a complete authored second-adventure quest resolution, browser playthrough, full-suite top-down ablations, and friend-release handoff remain open.

Do not mark P11–P16 Done until each ticket's acceptance criteria are demonstrated. This remediation addresses reproduced defects and adds vertical slices; it is not a claim of full release completion.

