import pytest
import httpx
import os
from src.core.llm_client import ModelRouter

pytestmark = pytest.mark.integration

@pytest.mark.asyncio
async def test_live_mgl_connection():
    """
    Test direct connection to the Neo4j-backed MGL service.
    Skips if the service isn't currently running.
    """
    async with httpx.AsyncClient() as client:
        try:
            mgl_url = os.getenv("MGL_URL", "http://127.0.0.1:8080")
            resp = await client.get(f"{mgl_url}/docs", timeout=2.0)
            assert resp.status_code == 200
        except httpx.RequestError as e:
            pytest.skip(f"MGL Graph Service currently offline: {e}")

@pytest.mark.asyncio
async def test_live_desktop_llm_connection():
    """
    Test whether the Desktop LM Studio node (Story Model) is responding.
    """
    router = ModelRouter()
    url = router.profiles["desktop"]["story_url"]
    async with httpx.AsyncClient() as client:
        try:
            # We query the health/models endpoint instead of running a full prompt to save compute time
            resp = await client.get(f"{url}/models", timeout=3.0)
            assert resp.status_code == 200
            data = resp.json()
            assert "data" in data
        except httpx.RequestError:
            pytest.skip("Desktop LM Studio node currently offline.")

@pytest.mark.asyncio
async def test_live_macbook_llm_connection():
    """
    Test whether the Macbook LM Studio node (Validation/Parsing) is responding.
    """
    router = ModelRouter()
    url = router.profiles["mac"]["logic_url"]
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{url}/models", timeout=3.0)
            assert resp.status_code == 200
            data = resp.json()
            assert "data" in data
        except httpx.RequestError:
            pytest.skip("Macbook LM Studio node currently offline.")
