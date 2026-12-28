# F1 Verification Report — Release Regression & Storage Isolation (`DND-089`)

- **Date:** 2026-12-28
- **Status:** `PASS` (with 1 outdated test assertion updated and re-verified)
- **Tested revision (`HEAD`):** `62041cfb5c51594a08359da63f0837651a0ed71e` (F0 checkpoint)
- **Repository:** `E:\ai\dnd`
- **External inference / live DB writes:** None (`0` live calls; all 5 live store files byte-identical before and after)

## 1. Isolation Proof

Before executing the suite, all store paths and external credentials were redirected to an isolated temporary root (`E:\ai\dnd\.pytest_f1_gate`, removed after completion):

```powershell
$env:DND_DATA_DIR = "E:\ai\dnd\.pytest_f1_gate\data"
$env:DND_CATALOG_DB = "E:\ai\dnd\.pytest_f1_gate\data\catalog.db"
$env:DND_DIAGNOSTICS_DB = "E:\ai\dnd\.pytest_f1_gate\data\diagnostics.db"
$env:DND_DATABASE_URL = "sqlite:///E:/ai/dnd/.pytest_f1_gate/f1_state.db"
$env:DND_QDRANT_URL = ""
$env:QDRANT_URL = ""
$env:OPENROUTER_API_KEY = ""
$env:VOICE_API_KEY = ""
$env:ELEVENLABS_API_KEY = ""
$env:CLOUDFLARE_TUNNEL_ENABLED = "false"
```

### Live Store Integrity (SHA-256 Before vs. After Full Suite)

| File | Bytes | SHA-256 | Result |
| --- | ---: | --- | --- |
| `dnd_state.db` | `3194880` | `96BFE8B54D648BE7732DFDBC3DD2149CEE5BF327188EE23AEE2BF5B5EA901475` | `UNCHANGED` |
| `data/catalog.db` | `2297856` | `D02BAC123888F5D7AFF04B3B639234EFA471AD2C97FABE43724FF89EBBB8BEDC` | `UNCHANGED` |
| `data/diagnostics.db` | `45056` | `2EA30628D1D8CFAC42927350C84C9ECD2950ADA8D72ED3ECBA8DCD0133027F3E` | `UNCHANGED` |
| `data/campaigns/default/kgk.db` | `10510336` | `63B50B0A3DB479CFD9E2A951034E237643BB99A15E71BA0C1021647867732FAB` | `UNCHANGED` |
| `data/campaigns/default/graph.json` | `6741` | `38BAFFBC6A92FF11396B200F89290799802E3EF1DA9E66F0FF517D6F6BEB9788` | `UNCHANGED` |

## 2. Test & Build Results

| Command | Result | Duration | Notes |
| --- | --- | --- | --- |
| `.\.venv\Scripts\python.exe -m pytest tests -v --tb=short --basetemp E:\ai\dnd\.pytest_f1_gate\tmp` | **169 passed, 1 failed, 0 skipped, 1 warning** | `717.17s` (`0:11:57`) | 170 collected across 48 test files. Existing Starlette/AnyIO deprecation warning. |
| `.\.venv\Scripts\python.exe -m pytest tests/test_diagnostics_anchors.py -v --basetemp E:\ai\dnd\.pytest_f1_gate\tmp_retest` (after fix) | **5 passed, 0 failed, 0 skipped, 1 warning** | `14.24s` | Verified updated assertion on `postcommit_pending`. |
| `cd client; npm run build` | **PASS** (`1,756` modules transformed) | `358ms` | Exit code `0`; `dist/assets/index-Ca9Q7xkT.js` `348.86 kB`. |

### Single Failure Found & Resolved

- **Test:** `tests/test_diagnostics_anchors.py::test_diagnostics_analytics_endpoint_and_invite_guard` (line 69)
- **Failure:** `AssertionError: Extra items in the left set: 'postcommit_pending'` (expected `{"enabled", "mode", "revision"}`).
- **Root cause:** `src/api/v2_routes.py:1164` intentionally exposes the player-safe boolean `postcommit_pending` as part of the public governance summary introduced in the F0 postcommit-recovery checkpoint; the test assertion predated that field. Zero private agent diagnostics or intentions leaked.
- **Minimal fix:** Updated [test_diagnostics_anchors.py](../../tests/test_diagnostics_anchors.py#L69-L70) to assert `{"enabled", "mode", "revision", "postcommit_pending"}` and `isinstance(..., bool)`. Re-ran `tests/test_diagnostics_anchors.py`: **`5 passed, 1 warning in 14.24s`**.

## 3. Deferred & Unverified Items (Not F1 Blockers)

- **Browser / UI journey (F2 — `DND-086`):** Real interactive desktop & mobile playtest in a browser against an isolated backend is not covered by F1 and remains the next gate.
- **Contingent second starter (`DND-087`):** `dying_kingdom` unit/isolation checks passed; interactive UI journey belongs to F2.
- **Live narration quality & remote friend handoff (F3 — `DND-090`):** Not run in F1.
- **Existing Starlette/AnyIO warning:** `anyio.abc.BlockingPortal` deprecation warning (non-blocking, upstream dependency).
- **Pre-existing local exclusions preserved:** `start.bat`, `dnd_state.db.bak_before_slot_clear`, and the 15 historical `.pytest_*` directories were not modified or removed.
- **MSR:** Deferred and out of scope.

## 4. Next Action

F1 is complete and passed. Stopped before F2 (actual desktop/mobile browser journey) awaiting owner authorization.
