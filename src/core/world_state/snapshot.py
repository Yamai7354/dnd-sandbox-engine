"""
WS-12: Snapshot System
WS-70: State Size Optimization
WS-71: Lazy Loading System

Graph-native rewrite: snapshots are exported from the WorldQueryAPI
and stored as JSON files inside the Obsidian vault under .state/snapshots/.
"""
import json
from typing import Dict, Any
from .query import WorldQueryAPI
from ..vault import VaultManager


class SnapshotManager:
    def __init__(self, query_api: WorldQueryAPI, vault_manager: VaultManager):
        self.query_api = query_api
        self.vault = vault_manager

    async def generate_full_snapshot(self):
        """
        WS-12: Dump the current world state to vault snapshot files.
        Splits by entity type to satisfy WS-70 (size optimization) and WS-71 (lazy loading).
        """
        self.vault.ensure_dir(".state/snapshots")

        worlds = await self.query_api.get_entities_by_type("world")
        if not worlds:
            return

        world_data = worlds[0].get("properties", {})
        self._write_snapshot("world_base.json", world_data)

        for entity_type in ["continent", "country", "settlement", "faction"]:
            nodes = await self.query_api.get_entities_by_type(entity_type)
            if nodes:
                self._write_snapshot(
                    f"{entity_type}_state.json",
                    {n.get("id", "unknown"): n.get("properties", {}) for n in nodes}
                )

    def _write_snapshot(self, filename: str, data: Dict[str, Any]):
        filepath = f".state/snapshots/{filename}"
        self.vault.write_markdown(filepath, json.dumps(data, indent=2))

    def load_lazy_region(self, region_type: str) -> Dict[str, Any]:
        """
        WS-71: Load a specific region snapshot from vault without touching the graph.
        Returns empty dict if snapshot doesn't exist yet.
        """
        filepath = f".state/snapshots/{region_type}_state.json"
        raw = self.vault.read_markdown(filepath)
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except Exception:
            return {}
