import os
import sys
from pathlib import Path
from typing import Any

import pytest

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


class MockLLMRouter:
    """Deterministic no-network LLM router double for automated acceptance tests."""

    def __init__(self, reply: str = "You step forward into the quiet stone hall."):
        self.reply = reply
        self.calls: list[dict[str, Any]] = []

    def status(self) -> dict[str, Any]:
        return {"profile": "mock", "voice_model": "mock-voice", "helper_model": "mock-helper"}

    async def stream_role(self, role: str, messages: list[dict[str, str]], **kwargs):
        self.calls.append({"role": role, "messages": messages, "kwargs": kwargs})
        yield self.reply

    async def generate_text(self, prompt: str, **kwargs) -> str:
        self.calls.append({"role": "generate_text", "prompt": prompt, "kwargs": kwargs})
        return self.reply

    async def call_role(self, role: str, messages: list[dict[str, str]], **kwargs) -> str:
        self.calls.append({"role": role, "messages": messages, "kwargs": kwargs})
        return self.reply

    async def complete_json(self, role: str, messages: list[dict[str, str]], **kwargs) -> dict[str, Any]:
        self.calls.append({"role": role, "messages": messages, "kwargs": kwargs})
        return {}


class MockVectorStore:
    """In-memory vector store double verifying namespace isolation without Qdrant."""

    def __init__(self):
        self.records: list[Any] = []

    def upsert(self, record: Any) -> None:
        self.records = [
            r for r in self.records
            if not (getattr(r, "entity_id", None) == getattr(record, "entity_id", None)
                    and getattr(r, "namespace", None) == getattr(record, "namespace", None))
        ]
        self.records.append(record)

    def search(self, query_vector: list[float], *, namespaces: list[str] | None = None, top_k: int = 8) -> list[Any]:
        ns_set = set(namespaces or [])
        hits = [
            r for r in self.records
            if not ns_set or getattr(r, "namespace", None) in ns_set
        ]
        return hits[:top_k]


class OfflineClientDouble:
    """Stub for local Decision/Embed/Rerank clients so tests never hit shared ports."""

    def __init__(self, online: bool = False):
        self.online = online

    async def decide(self, *args, **kwargs):
        return None

    async def embed(self, *args, **kwargs):
        return None

    async def embed_batch(self, *args, **kwargs):
        return []

    async def rerank(self, *args, **kwargs):
        return []


@pytest.fixture
def isolated_data_dir(tmp_path: Path) -> Path:
    data_dir = tmp_path / "dnd_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


@pytest.fixture
def isolated_db(tmp_path: Path):
    from core.database import init_db

    db_file = tmp_path / "test_runtime.db"
    session = init_db(f"sqlite:///{db_file.as_posix()}")
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def mock_llm_router() -> MockLLMRouter:
    return MockLLMRouter()


@pytest.fixture
def mock_vector_store() -> MockVectorStore:
    return MockVectorStore()


@pytest.fixture
def isolated_memory_hub(isolated_data_dir: Path, mock_vector_store: MockVectorStore):
    from core.memory.hub import CampaignMemoryHub

    hub = CampaignMemoryHub(
        "test-campaign",
        data_root=isolated_data_dir,
        qdrant_url="",
        qdrant_store=mock_vector_store,
        use_memory_only=True,
    )
    try:
        yield hub
    finally:
        hub.close()


@pytest.fixture
def isolated_app(
    isolated_db,
    isolated_data_dir: Path,
    isolated_memory_hub,
    mock_llm_router: MockLLMRouter,
    mock_vector_store: MockVectorStore,
    monkeypatch,
):
    from api.app import create_app
    from core.dm_pipeline_v2 import DMPipelineV2

    monkeypatch.delenv("DND_INVITE_TOKEN", raising=False)
    monkeypatch.setenv("DND_DATA_DIR", str(isolated_data_dir))
    monkeypatch.setenv("QDRANT_URL", "")

    pipeline = DMPipelineV2(
        llm_router=mock_llm_router,
        decision_client=OfflineClientDouble(),
        embed_client=OfflineClientDouble(),
        rerank_client=OfflineClientDouble(),
    )
    application = create_app(
        db=isolated_db,
        data_root=isolated_data_dir,
        campaign_id="test-campaign",
        world_id="test-world",
        llm_router=mock_llm_router,
        memory_hub=isolated_memory_hub,
        pipeline=pipeline,
        qdrant_url="",
        qdrant_store=mock_vector_store,
        mount_frontend=False,
    )
    return application


@pytest.fixture
def isolated_client(isolated_app):
    from fastapi.testclient import TestClient

    return TestClient(isolated_app)
