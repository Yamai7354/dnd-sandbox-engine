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

## 5. Next Action

F1 is finalized and passed (**170/170** isolated tests). Stopped before F2 awaiting owner authorization.
