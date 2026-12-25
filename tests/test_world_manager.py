import pytest
import pytest_asyncio
from unittest.mock import AsyncMock
from src.core.world_state.manager import WorldStateManager

@pytest_asyncio.fixture
async def world_manager():
    return WorldStateManager()

@pytest.mark.asyncio
async def test_initialize_world(httpx_mock, world_manager):
    # Mock validation as True
    world_manager.validator.validate_update = AsyncMock(return_value=True)
    
    # Mock Broadcast endpoint
    httpx_mock.add_response(method="POST", json={"success": True})
    
    # Run
    initial_data = {"name": "Test Realm", "seed": "42"}
    world_id = await world_manager.initialize_world(initial_data)
    
    assert world_id.startswith("WLD-")
    
@pytest.mark.asyncio
async def test_apply_patch_fails_validation(httpx_mock, world_manager):
    # Mock semantic validation failure (Mistral says NO)
    world_manager.validator.validate_update = AsyncMock(return_value=False)
    
    # Mock Broadcast endpoint (blocked validation creates a broadcast)
    httpx_mock.add_response(method="POST", json={"success": True})
    
    # Apply patch
    result = await world_manager.apply_patch("ent_1", {"name": "New Entity"})
    
    # Must fail because validation failed
    assert result is False
