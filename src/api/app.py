"""Clean FastAPI entry point for the D&D Sandbox v2 engine.

Serves:
- ``GET /api/health``
- ``/api/v2/*`` (RuleSets, streaming DM Pipeline v2 + MAR, KGK/NetworkX, Qdrant, Lorebook, Clocks, Speech)
- ``client/dist/`` static React PWA at ``/``
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

_ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(_ENV_PATH)

from api.v2_routes import build_v2_router
from core.database import init_db
from core.game_persistence import load_inventory
from core.llm_client import ModelRouter

app = FastAPI(title="D&D Sandbox Engine", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = init_db()
llm_router = ModelRouter()
inventory_engine = load_inventory(db)


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "version": "2.0.0",
        "llm_profile": llm_router.status(),
        "qdrant_collection": os.getenv("DND_QDRANT_COLLECTION", "dnd_kgk_768"),
    }


@app.websocket("/api/ws/state")
async def legacy_ws_close(ws: WebSocket):
    """Gracefully close stale v1 browser tabs instead of crashing into StaticFiles."""
    await ws.accept()
    await ws.close(code=1000)


app.include_router(
    build_v2_router(
        db=db,
        llm_router=llm_router,
        inventory_engine=inventory_engine,
    )
)

_DIST = Path(__file__).resolve().parent.parent.parent / "client" / "dist"
if _DIST.exists():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="frontend")
