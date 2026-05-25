import os
import time
import httpx
from typing import Dict, Any, Optional

from .schema import EntityType, create_entity_id
from .validation import WorldRuleValidator

LOG_SERVER_URL = "http://127.0.0.1:8001/api/broadcast"


class WorldStateManager:
    """
    WS-10: State Update Engine (Neo4j Cypher native)
    World entities are stored directly in Neo4j; DM conversation memory goes through MGL.
    """
    def __init__(self, neo_driver=None):
        self.neo_driver = neo_driver
        self.validator = WorldRuleValidator(self)
        self.events_in_tick = 0
        self.tuning = {"max_events_per_tick": 5, "chaos_modifier": 1.0}

    def reset_tick_events(self):
        self.events_in_tick = 0

    def _run_cypher(self, query: str, **params) -> list:
        """Run a Cypher query synchronously. Returns list of records as dicts."""
        if not self.neo_driver:
            return []
        try:
            with self.neo_driver.session() as session:
                result = session.run(query, **params)
                return [dict(record) for record in result]
        except Exception as e:
            print(f"Neo4j query failed: {e}")
            return []

    async def initialize_world(self, initial_data: Dict[str, Any]) -> str:
        """WS-3: World State Initializer"""
        world_id = create_entity_id(EntityType.WORLD)
        world_base = {
            "id": world_id,
            "entity_type": EntityType.WORLD.value,
            "name": initial_data.get("name", "New World"),
            "seed": initial_data.get("seed"),
            "schema_version": "1.0.0",
            "stability": 50,
            "tension": 10,
        }
        await self.apply_patch(world_id, world_base, source="orchestrator", event_type="create", description="World Initialized")
        return world_id

    async def get_entity(self, entity_id: str) -> Optional[Dict[str, Any]]:
        rows = self._run_cypher(
            "MATCH (n {id: $id}) RETURN properties(n) AS props",
            id=entity_id,
        )
        if rows:
            return {"properties": rows[0]["props"]}
        return None

    async def apply_patch(
        self,
        entity_id: str,
        patch_data: Dict[str, Any],
        parent_id: str = None,
        source: str = "system",
        event_type: str = "update",
        description: str = "",
    ) -> bool:
        """WS-10: Upsert entity into Neo4j and optionally add a CONTAINS edge to parent."""
        # CO-70: Activity Throttling
        if event_type not in ["update", "time_advance"]:
            if self.events_in_tick >= self.tuning["max_events_per_tick"]:
                await self.broadcast_log(entity_id, {}, source, "throttled", "Event skipped due to tick limit.")
                return False
            self.events_in_tick += 1

        existing = await self.get_entity(entity_id)
        existing_data = existing.get("properties", {}) if existing else {}
        full_data = {**existing_data, **patch_data}

        if not await self.validator.validate_update(entity_id, full_data, patch_data):
            await self.broadcast_log(entity_id, patch_data, source, "blocked", f"Semantic validation failed for {entity_id}")
            return False

        # Upsert entity node
        self._run_cypher(
            "MERGE (n {id: $id}) ON CREATE SET n += $props ON MATCH SET n += $props",
            id=entity_id,
            props=full_data,
        )

        # Create parent → child CONTAINS edge if specified
        if parent_id:
            self._run_cypher(
                "MATCH (p {id: $parent_id}), (c {id: $child_id}) MERGE (p)-[:CONTAINS]->(c)",
                parent_id=parent_id,
                child_id=entity_id,
            )

        await self.broadcast_log(entity_id, patch_data, source, event_type, description)
        return True

    def create_relationship(self, source_id: str, target_id: str, rel_type: str) -> bool:
        """Create a typed relationship between two existing nodes."""
        query = f"MATCH (a {{id: $src}}), (b {{id: $tgt}}) MERGE (a)-[:{rel_type}]->(b)"
        rows = self._run_cypher(query, src=source_id, tgt=target_id)
        return True  # _run_cypher returns [] on error but doesn't raise

    async def broadcast_log(self, entity_id: str, changes: Dict[str, Any], source: str, event_type: str, description: str):
        """WS-11: Stream event log to the visual log server."""
        payload = {
            "entity_id": entity_id,
            "timestamp": int(time.time()),
            "source": source,
            "event_type": event_type,
            "description": description,
            "changes": changes,
        }
        async with httpx.AsyncClient() as client:
            try:
                await client.post(LOG_SERVER_URL, json=payload, timeout=1)
            except Exception:
                pass

    async def delete_entity(self, entity_id: str, source: str = "system"):
        if not self.validator.check_referential_integrity(entity_id, is_delete=True):
            await self.broadcast_log(entity_id, {}, source, "blocked", f"Deletion of {entity_id} blocked by integrity checks")
            return
        self._run_cypher("MATCH (n {id: $id}) DETACH DELETE n", id=entity_id)
        await self.broadcast_log(entity_id, {}, source, "delete", f"Deleted {entity_id} from graph")
