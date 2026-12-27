"""Clean FastAPI entry point for the D&D Sandbox v2 engine.

Serves:
- ``GET /api/health``
- ``/api/v2/*`` (RuleSets, streaming DM Pipeline v2 + MAR, KGK/NetworkX, Qdrant, Lorebook, Clocks, Speech)
- ``client/dist/`` static React PWA at ``/``
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

_ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(_ENV_PATH)

from api.v2_routes import build_v2_router
from core.database import init_db, resolve_data_dir, resolve_database_url
from core.game_persistence import load_inventory
from core.llm_client import ModelRouter


def create_app(
    *,
    db: Any = None,
    database_url: str | None = None,
    data_root: Path | str | None = None,
    campaign_id: str | None = None,
    world_id: str | None = None,
    llm_router: Any = None,
    inventory_engine: Any = None,
    memory_hub: Any = None,
    pipeline: Any = None,
    speech: Any = None,
    qdrant_url: str | None = None,
    qdrant_store: Any = None,
    use_memory_only: bool = False,
    mount_frontend: bool = True,
) -> FastAPI:
    """Create a FastAPI app with explicit, optionally isolated runtime dependencies."""
    application = FastAPI(title="D&D Sandbox Engine", version="2.0.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    resolved_db = db if db is not None else init_db(database_url)
    resolved_router = llm_router if llm_router is not None else ModelRouter()
    resolved_inventory = inventory_engine if inventory_engine is not None else load_inventory(resolved_db)

    application.state.db = resolved_db
    application.state.llm_router = resolved_router
    application.state.inventory_engine = resolved_inventory
    application.state.database_url = resolve_database_url(database_url) if db is None else "injected"
    application.state.data_dir = str(resolve_data_dir(data_root))

    @application.get("/api/health")
    def health():
        return {
            "ok": True,
            "version": "2.0.0",
            "llm_profile": resolved_router.status(),
            "qdrant_collection": os.getenv("DND_QDRANT_COLLECTION", "dnd_kgk_768"),
            "data_dir": application.state.data_dir,
        }

    @application.websocket("/api/ws/state")
    async def legacy_ws_close(ws: WebSocket):
        """Gracefully close stale v1 browser tabs instead of crashing into StaticFiles."""
        await ws.accept()
        await ws.close(code=1000)

    v2_router = build_v2_router(
        db=resolved_db,
        llm_router=resolved_router,
        inventory_engine=resolved_inventory,
        memory_hub=memory_hub,
        pipeline=pipeline,
        speech=speech,
        campaign_id=campaign_id,
        world_id=world_id,
        data_root=data_root,
        qdrant_url=qdrant_url,
        qdrant_store=qdrant_store,
        use_memory_only=use_memory_only,
    )
    application.include_router(v2_router)

    if mount_frontend:
        dist = Path(__file__).resolve().parent.parent.parent / "client" / "dist"
        if dist.exists():
            application.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

    return application


_DEFAULT_APP: FastAPI | None = None


def __getattr__(name: str) -> Any:
    """Lazily instantiate module-level ``app`` so importing ``create_app`` never touches live stores."""
    global _DEFAULT_APP
    if name == "app":
        if _DEFAULT_APP is None:
            _DEFAULT_APP = create_app()
        return _DEFAULT_APP
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
