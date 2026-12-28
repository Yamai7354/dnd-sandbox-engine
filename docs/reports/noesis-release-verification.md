# F1 Verification Report — Release Regression & Storage Isolation (`DND-089`)

- **Date:** 2026-12-28
- **Status:** `PASS` (finalized — full 170/170 isolated suite green)
- **Final tested revision (`HEAD`):** `eea4f8f3064037c0bb40238c2f59664912b45e5a` (`eea4f8f test(noesis): align governance summary assertion and record F1 verification`)
- **Prior F0 checkpoint:** `62041cfb5c51594a08359da63f0837651a0ed71e`
- **Repository:** `E:\ai\dnd`
- **External inference / live DB writes:** None (`0` live calls; all 5 live store files byte-identical before and after both runs)

## 1. Isolation Proof

All store paths and external credentials were redirected to an isolated temporary root (`E:\ai\dnd\.pytest_f1_final`, removed after completion):

```powershell
$env:DND_DATA_DIR = "E:\ai\dnd\.pytest_f1_final\data"
$env:DND_CATALOG_DB = "E:\ai\dnd\.pytest_f1_final\data\catalog.db"
$env:DND_DIAGNOSTICS_DB = "E:\ai\dnd\.pytest_f1_final\data\diagnostics.db"
$env:DND_DATABASE_URL = "sqlite:///E:/ai/dnd/.pytest_f1_final/f1_state.db"
$env:DND_QDRANT_URL = ""
$env:QDRANT_URL = ""
$env:OPENROUTER_API_KEY = ""
$env:VOICE_API_KEY = ""
$env:ELEVENLABS_API_KEY = ""
$env:CLOUDFLARE_TUNNEL_ENABLED = "false"
```

### Live Store Integrity (SHA-256 Before vs. After Final Full Rerun on `eea4f8f`)

| File | Bytes | SHA-256 | Before | After |
| --- | ---: | --- | --- | --- |
| `dnd_state.db` | `3194880` | `96BFE8B54D648BE7732DFDBC3DD2149CEE5BF327188EE23AEE2BF5B5EA901475` | Match | `UNCHANGED` |
| `data/catalog.db` | `2297856` | `D02BAC123888F5D7AFF04B3B639234EFA471AD2C97FABE43724FF89EBBB8BEDC` | Match | `UNCHANGED` |
| `data/diagnostics.db` | `45056` | `2EA30628D1D8CFAC42927350C84C9ECD2950ADA8D72ED3ECBA8DCD0133027F3E` | Match | `UNCHANGED` |
| `data/campaigns/default/kgk.db` | `10510336` | `63B50B0A3DB479CFD9E2A951034E237643BB99A15E71BA0C1021647867732FAB` | Match | `UNCHANGED` |
| `data/campaigns/default/graph.json` | `6741` | `38BAFFBC6A92FF11396B200F89290799802E3EF1DA9E66F0FF517D6F6BEB9788` | Match | `UNCHANGED` |

## 2. Final Verification Results (`eea4f8f`)

| Command | Result | Duration | Notes |
| --- | --- | --- | --- |
| `.\.venv\Scripts\python.exe -m pytest tests -v --tb=short --basetemp E:\ai\dnd\.pytest_f1_final\tmp` | **170 passed, 0 failed, 0 skipped, 1 warning** | `716.49s` (`0:11:56`) | Exit code `0`; all 48 test files passed. Existing upstream warning: `Starlette/anyio.abc.BlockingPortal` deprecation. |
| `cd client; npm run build` (prior F1 build, frontend unchanged) | **PASS** (`1,756` modules transformed) | `358ms` | Exit code `0`; `dist/assets/index-Ca9Q7xkT.js` `348.86 kB`. |

## 3. Initial Run & Resolved Test Drift (Historical Record)

- Initial full run against F0 checkpoint `62041cf`: **`169 passed, 1 failed, 0 skipped, 1 warning`** in `717.17s` (`0:11:57`).
- Single failure: `tests/test_diagnostics_anchors.py::test_diagnostics_analytics_endpoint_and_invite_guard` line 69 — outdated 3-key assertion missing `postcommit_pending`, which `src/api/v2_routes.py:1164` intentionally exposes as a player-safe boolean in the public governance summary.
- Fix committed at `eea4f8f`: updated [test_diagnostics_anchors.py](../../tests/test_diagnostics_anchors.py#L69-L70) to assert `{"enabled", "mode", "revision", "postcommit_pending"}` and `isinstance(..., bool)`.
- Targeted re-run passed **`5 passed, 0 failed, 0 skipped, 1 warning`** (`14.24s`), followed by the final full rerun above (**`170 passed, 0 failed, 0 skipped, 1 warning`**).

## 4. Deferred & Unverified Items (Not F1 Blockers)

- **Browser / UI journey (F2 — `DND-086`):** Real interactive desktop & mobile playtest in a browser against an isolated backend belongs to F2.
- **Contingent second starter (`DND-087`):** `dying_kingdom` unit/isolation checks passed; interactive UI journey belongs to F2.
- **Live narration quality & remote friend handoff (F3 — `DND-090`):** Not run in F1.
- **Upstream warning:** `anyio.abc.BlockingPortal` deprecation warning in `starlette/testclient.py:40` (non-blocking).
- **Pre-existing local exclusions preserved:** `start.bat`, `dnd_state.db.bak_before_slot_clear`, and the 15 historical `.pytest_*` directories were not modified or removed.
- **MSR:** Deferred and out of scope.

## 5. F2 — Actual Browser Game Journey (`DND-086`, `DND-087`, Creator Coverage)

- **Date:** 2026-12-28
- **Environment:** Isolated `create_app()` server on `http://127.0.0.1:8012` with `E:\ai\dnd\.pytest_f2_journey` and deterministic offline LLM substitute (`0` external calls). Server stopped and temp directory removed afterward.
- **Live store integrity (SHA-256 after F2):** All 5 live store files (`dnd_state.db`, `data/catalog.db`, `data/diagnostics.db`, `data/campaigns/default/kgk.db`, `data/campaigns/default/graph.json`) verified **`UNCHANGED`**.
- **Network & Console Errors:** **`0` failed HTTP requests (`>= 400`)**, **`0` console errors**.

| Journey | Result | Evidence |
| --- | --- | --- |
| Main menu & starter gating (1280×800) | `PASS` | `The Open Road` and `The Dying Kingdom` playable; 4 preview starters disabled (`Not yet playable`). |
| Stoneglass (`The Open Road`) full loop | `PASS` | Entered as Rowan Vale → spoke with Mara Kell (`18:05`) → examined Shipping ledger (`18:10`) → checked Map/Hero/Journal → traveled to Tidewatch Pier (`18:40`) → distracted Brinecrawler (`d20 13 + 2 = 15`, `Broken signal mechanism` revealed) → Menu → My worlds → reload restored exact state (`18:42`, `24/24` HP, scene & artwork). |
| `The Dying Kingdom` isolation check | `PASS` | Launched as Aldric Vance at `King's Ford` with `Captain Brenna`, `Peddler Orin`, `Blackiron Halberd`, `Ashen Rain Cloak`, `The Contested Seal` — zero bleed from Stoneglass. |
| Custom World Creator | `PASS` (minor caveats) | Created draft `DRF-86B42946DC`, approved, launched `Watch Hamlet` as `Soren Holt` (HTTP 200 across `/drafts`, `/hero-options`, `/launch`). |
| Diagnostics (`?diagnostics=1`) | `PASS` (CSS fix applied) | Loaded HTTP 200 with zero token errors; all tabs populated live data. |
| Mobile viewport (`390×844`) | Fixed after QA | Initial run caught horizontal overflow (`522.3px` `.scene-header` clipping `Reset`/`Send action`). Fixed with responsive wrapping and icon-only labels on narrow viewports in `client/src/reader.css`. |

### Defects Found & Status

- **Blocker:** None.
- **Major (fixed in this pass):**
  1. Mobile (`390×844`) horizontal overflow in `client/src/reader.css` — fixed via wrapping `.scene-header`/`.scene-status`, icon-only header buttons on narrow screens, and `max-width: 100vw; overflow-x: hidden`.
  2. Diagnostics top bar overflow at `1280×800` in `client/src/components/diagnostics.css` — fixed via `height: auto; flex-wrap: wrap` on `.diag-topbar`, `.diag-topbar-left`, `.diag-topbar-right`, and `.diag-tabs`.
- **Minor (deferred, non-blocking for offline Stoneglass RC):**
  1. Custom world starts in `"Your adventure awaits"` and offline fixture `generate_text` returns raw JSON string on `Begin adventure`.
  2. Custom creator displays raw ID `cat:magic_trad:hearth_warding` and lacks an explicit compile-profile selector.
  3. Prologue `Enter the world` button sits partially below the fold at `1280×800`.
  4. Diagnostics `Runtime & API` route table prints duplicated `/api/v2/api/v2/...` prefix.

## 6. F2 Post-Fix Verification & Acceptance Checks (1–7)

- **Reproducible isolated backend acceptance command:**
  ```powershell
  $isoRoot = 'E:\ai\dnd\.pytest_f2_checks'
  $env:DND_DATA_DIR = "$isoRoot\data"; $env:DND_CATALOG_DB = "$isoRoot\data\catalog.db"
  $env:DND_DIAGNOSTICS_DB = "$isoRoot\data\diagnostics.db"
  $env:DND_DATABASE_URL = "sqlite:///$($isoRoot -replace '\\','/')/f2_checks.db"
  $env:DND_QDRANT_URL = ""; $env:QDRANT_URL = ""; $env:OPENROUTER_API_KEY = ""
  $env:ELEVENLABS_API_KEY = ""; $env:CLOUDFLARE_TUNNEL_ENABLED = "false"
  .\.venv\Scripts\python.exe -m pytest tests/test_stoneglass_opening.py tests/test_starter_navigation.py tests/test_p12_guided_creation.py tests/test_p15_p16_starters_and_release.py tests/test_causal_distribution.py tests/test_postcommit_recovery.py -v --basetemp "$isoRoot\tmp"
  ```
- **Result:** **`19 passed, 0 failed, 0 skipped, 1 warning in 142.79s (0:02:22)`** (exit code `0`; upstream `anyio.abc.BlockingPortal` deprecation warning).
  1. Stoneglass full quest (trade, equip, reward, relationship): `test_complete_stoneglass_opening` — **`PASSED`**.
  2. Second Stoneglass gameplay path (combat branch, persistent HP, exactly-once XP): `test_combat_branch_has_persistent_hp_and_exactly_once_xp` — **`PASSED`**.
  3. Starter isolation / Dying Kingdom & save-reload switch-back: `test_starter_launch_resume_isolation` & `test_p16_starter_registry_isolation_and_gates` — **`PASSED`**.
  4. Constrained custom world, exclusions, invalid-request rejection, hero validation: `test_p12_*` (4/4) — **`PASSED`**.
  5. Post-CSS-fix browser verification (`http://127.0.0.1:8012`, `0` console errors, `0` HTTP `>=400`):
     - **Mobile (`390×844`):** **`PASS`** — **`0/20` overflowing buttons** (`banner` `w=390`, `Regenerate` `x=310..342`, `Reset` `x=346..378`, `Send action` `x=323.2..366.2`, bottom nav `x=5..385`). Screenshot: `step_12_shot_1.png`.
     - **Diagnostics topbar (`1280×800`):** **`PASS`** — wraps into 3 non-overlapping rows (`NOESIS · DIAGNOSTICS` `y=6..27.6`, 9 tabs `y=38.4..62.8`, controls `y=73.6..99.6` with `Exit` at `x=448.98..489.61`, `Refresh` clicked OK). Screenshot: `step_14_shot_1.png`.
  6. Existing causal distribution & postcommit recovery diagnostics: `test_causal_distribution.py` (4/4) & `test_postcommit_recovery.py` (6/6) — **`PASSED`**.
- **Frontend production build:** `cd client; npm run build` → **`✓ built in 298ms`** (`1,756` modules, `dist/assets/index-W2p6M_EP.css` `51.31 kB`, `dist/assets/index-D_Yfn0z_.js` `348.86 kB`, exit code `0`).
- **Live store integrity (SHA-256 after F2):** All 5 live store files **byte-identical**.
- **Note:** Initial F2 browser run also recorded 4 Minor non-blocking items (custom world offline fixture JSON string, raw catalog ID label in creator, prologue button fold position at `1280×800`, and duplicated `/api/v2/api/v2/` display prefix in diagnostics route table); left deferred per F2 blocker-only scope.

## 7. Final F2 Pure Real-UI Verification (No pytest, No Direct API Calls)

- **Date:** 2026-12-28 | **Server:** Isolated `http://127.0.0.1:8012` (`E:\ai\dnd\.pytest_f2_journey`, offline deterministic fixture, `0` external calls; stopped and deleted after run).
- **Console / HTTP errors:** **`0` console errors**, **`0` HTTP 4xx/5xx errors** (1 transient client-cancelled `GET /api/v2/scene/objects` `net::ERR_ABORTED` on rapid tab navigation after equipping).
- **Blocking issues:** **None.**

| Real-UI Journey | Observed Outcome |
| --- | --- |
| 1. Stoneglass complete quest (`Rowan Vale`) | Spoke Mara Kell (`18:05`) → examined Shipping ledger (`18:10`) → traveled Lantern Market (`18:40`) → bought `Tideforged Cutlass` (`45g`, `60g -> 15g`, stock `2 -> 1`) → equipped `[main_hand]` in Hero drawer → traveled Tidewatch Pier (`19:45`) → distracted Brinecrawler (`d20 18 + 2 = 20` on attempt 3) → examined Broken signal mechanism (`19:56`) → returned Harbor → Presented evidence (`20:31`): **`+25 gold` (`40g` total), `+80 XP`, `The Missing Ships (resolved)`, `Harbor Guild friendly (+3)`**. |
| 2. Combat alternative (`Combat Rowan`) | Traveled Tidewatch Pier (`18:30`) → Round 1 miss (`d20 2 + 3 = 5 vs AC 12`) → Round 2 hit `5 dmg` (`8/13 HP`), retaliated `-4 HP` (`20/24`) → Round 3 crit (`d20 20 + 3 = 23`), `11 dmg` (**`0/13 HP`, `+55 XP`**, Broken signal mechanism revealed). |
| 3. Dying Kingdom resume & switch-back (`Aldric Vance`) | Spoke Captain Brenna (`18:05`) → Menu → My worlds → reloaded Aldric Vance (`King's Ford`, `18:05`, `60g` persisted) → switched back to Rowan Vale (`Stoneglass Harbor`, `40g`, `20:31`, `XP 80`, `Tideforged Cutlass [main_hand]`, `The Missing Ships (resolved)`, `Harbor Guild +3` intact, zero bleed). |
| 4. Constrained custom world (`Kaelen` / `Saltmire`) | Dark fantasy → excluded `magic_tradition` (`rev 5`, **`dark fantasy none magic`**) → hero choices had no wizard/mage professions → entered `Watch Hamlet` as Lv 1 Elf Scout → spoke Warden Tessa (`18:05`) → traveled `Mill Pond` (`18:35`, `Broker Vance`, `Ridge Stalker`) → Menu → My worlds → reloaded (`Mill Pond`, `18/18 HP`, `18:35`, `60g` persisted). |
| 5. Diagnostics causal & recovery (`?diagnostics=1`) | Scoped to `drf-a6439584e2` (`r13 / b0`, `t=35m`): `38` traces, `0` LLM/truncated/failed calls, `Outbox 0 pending / 0 failed` (`5/5 projected`), `Postcommit queue: 4 completed, 0 pending/failed/blocked`, **`Causal event distribution: 13 delivered, 0 pending/shadow/suppressed`**, `3` cognition profiles (`ACT-A6F2309D6C`, `ACT-25F4804304`, `CR-825f0089f377f5e50ed9`). |

- **Live store integrity (SHA-256 after real-UI run):** All 5 live store files **byte-identical**.
- **Screenshots captured:** `step_39_shot_1_hero_after_quest.png`, `step_43.png`, `step_47_shot_1_my_worlds_list.png`, `step_49_shot_1_rowan_vale_switched_back_hero.png`, `step_65.png`, `step_69_shot_1_diag_overview_trends.png`, `step_71_shot_1_diag_agents_governance.png`, `step_71_shot_2_diag_traces_llm.png`, `step_78_shot_1_diag_execution_inspector.png`.

## 8. F3 — Offline Release Candidate Decision Record (`DND-089` / `DND-090`)

- **Date:** 2026-12-28 | **Release status:** **`F3 APPROVED & CLOSED — OFFLINE RC`**.
- **Offline RC definition:** "Offline RC" means verification used **offline deterministic inference doubles** (`0` live calls), not that the standard `start.bat` launcher guarantees offline operation when cloud API keys/profiles are configured.
- **Local-only access configuration:** Set `DND_APP_HOST=127.0.0.1`, `CLOUDFLARE_TUNNEL_ENABLED=false`, and `TAILSCALE_SERVE_ENABLED=false`.
- **Approved regression rerun waiver:** Owner approved waiving a post-F2 backend pytest rerun because backend runtime code is unchanged since F1's **`170 passed, 0 failed, 0 skipped, 1 warning`** isolated rerun at `eea4f8f` (`716.49s` / `0:11:56`). F2 changed CSS only (`client/src/reader.css`, `client/src/components/diagnostics.css`), rebuilt cleanly via `cd client; npm run build` (`✓ built in 298ms`, `1,756` modules), and browser-verified across `390×844` mobile (`0/20` overflowing buttons) and `1280×800` desktop (`0` console errors, `0` HTTP `>=400`). Final pure real-UI F2 verification passed all 5 journeys at `b26abef`.
- **Unverified items (`NOT RUN`):** Live OpenRouter narration and remote friend play remain **unverified** and require separate owner authorization.
- **Friend-facing launch package:** [noesis-launch-guide.md](../noesis-launch-guide.md) (quick start/continue, backup/restore, secret-free local-only config checklist, known issues, preview status, human playtest rubric).

### Ticket Reconciliation (`DND-086`–`DND-090`)

| Ticket | Status | Evidence / Notes |
| --- | --- | --- |
| `DND-086` | `Done` (offline RC) | Full Stoneglass real-UI journey passed (`Rowan Vale` distract + `Combat Rowan` combat branches, purchase, equip, reward, journal, reload). |
| `DND-087` | `Done` (offline RC) | `The Dying Kingdom` launched, spoke with Captain Brenna, reloaded, switched back to Stoneglass with zero bleed. |
| `DND-088` | `Deferred` | 4 remaining starters (`lurking_dark`, `blood_and_iron`, `courts_and_daggers`, `long_wander`) remain intentionally labeled previews. |
| `DND-089` | `Done` | Full isolated `170/170` backend suite (`eea4f8f`) + `19/19` F2 acceptance suite + production build (`298ms`) + 5/5 live DB SHA-256 unchanged. |
| `DND-090` | `Offline RC Ready` | Launch guide & human rubric delivered; **live OpenRouter narration & remote friend access NOT RUN** (require explicit owner authorization with cost/privacy review). |

### Owner Decision Options (No Further NOESIS Development in This Plan)

1. **Ship / play offline RC as-is** (deterministic tests passed; ready for local manual play).
2. **Authorize an opt-in live playtest** (owner runs `start.bat` with OpenRouter enabled and scores the rubric in `docs/noesis-launch-guide.md`; cost depends on token usage per turn).
3. **Hold for a named blocker** (none currently open; 4 Minor items documented in F2).

## 9. Next Action

Stopped after **F3**. Do not push, modify live saves, enable remote exposure, start **F4** (MSR precursor experiments), or initialize MSR without explicit owner authorization.
