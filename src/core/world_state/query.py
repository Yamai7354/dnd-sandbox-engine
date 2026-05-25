from typing import List, Dict, Any, Optional


class WorldQueryAPI:
    """
    WS-30: Query API (Neo4j Cypher native)
    WS-31: Context Builder for Agents
    """
    def __init__(self, neo_driver=None):
        self.neo_driver = neo_driver

    def _run_cypher(self, query: str, **params) -> list:
        if not self.neo_driver:
            return []
        try:
            with self.neo_driver.session() as session:
                result = session.run(query, **params)
                return [dict(record) for record in result]
        except Exception as e:
            print(f"WorldQueryAPI Neo4j failed: {e}")
            return []

    async def get_entity_by_id(self, entity_id: str) -> Optional[Dict[str, Any]]:
        rows = self._run_cypher(
            "MATCH (n {id: $id}) RETURN properties(n) AS props",
            id=entity_id,
        )
        if rows:
            return {"properties": rows[0]["props"]}
        return None

    async def get_entities_by_type(self, entity_type: str) -> List[Dict[str, Any]]:
        rows = self._run_cypher(
            "MATCH (n {entity_type: $entity_type}) RETURN properties(n) AS props",
            entity_type=entity_type,
        )
        return [{"properties": r["props"]} for r in rows]

    async def get_children(self, parent_id: str) -> List[Dict[str, Any]]:
        """WS-30: Retrieve entities connected via CONTAINS edge."""
        rows = self._run_cypher(
            "MATCH ({id: $parent_id})-[:CONTAINS]->(c) RETURN properties(c) AS props",
            parent_id=parent_id,
        )
        return [{"properties": r["props"]} for r in rows]

    async def build_llm_context(self, region_id: str = None) -> str:
        """WS-31: Build a compressed world context string for LLM injection."""
        context = []

        worlds = await self.get_entities_by_type("world")
        if worlds:
            w = worlds[0].get("properties", {})
            context.append(f"World: {w.get('name')} (Tone: {w.get('tone')}, Stability: {w.get('stability')})")

        if region_id:
            region_node = await self.get_entity_by_id(region_id)
            if region_node:
                region = region_node.get("properties", {})
                context.append(f"\nFocus Region: {region.get('name')} (Type: {region.get('entity_type')})")
                context.append(f"Details: {region.get('description', 'N/A')}")
                context.append(f"Tags: {', '.join(region.get('tags', []))}")

                children_nodes = await self.get_children(region_id)
                if children_nodes:
                    context.append("\nSub-Locations:")
                    for child_node in children_nodes:
                        child = child_node.get("properties", {})
                        context.append(f" - {child.get('name')} ({child.get('entity_type')}): {child.get('purpose', child.get('description', ''))}")

        return "\n".join(context)
