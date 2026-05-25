import pytest
from src.core.world_state.schema import (
    EntityType, create_entity_id, WorldSchema, SettlementSchema
)

def test_create_entity_id():
    world_id = create_entity_id(EntityType.WORLD)
    assert world_id.startswith("WLD-")
    assert len(world_id.split("-")[1]) == 8
    
    settlement_id = create_entity_id(EntityType.SETTLEMENT)
    assert settlement_id.startswith("STL-")

def test_world_schema_validation():
    # Valid schema
    world = WorldSchema(
        id="WLD-12345678",
        name="Test World",
        seed="1234",
        tone="Dark Fantasy"
    )
    assert world.entity_type == EntityType.WORLD
    assert world.stability == 50 # Default
    assert world.tension == 50 # Default
    
    # Invalid stability constraint properly verified by pydantic
    with pytest.raises(ValueError):
        WorldSchema(
            id="WLD-BAD",
            name="Bad World",
            stability=-10
        )
