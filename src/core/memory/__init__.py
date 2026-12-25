"""KGK + NetworkX memory hub for D&D campaigns.

All bare ``KnowledgeGraphKernel`` access is confined to ``hub.py``.
"""

from .hub import (
    DEFAULT_QDRANT_COLLECTION,
    DEFAULT_VECTOR_SIZE,
    CampaignMemoryHub,
    CampaignMemoryScope,
    assert_safe_collection_name,
    export_networkx_graph,
    load_networkx_graph,
)

__all__ = [
    "DEFAULT_QDRANT_COLLECTION",
    "DEFAULT_VECTOR_SIZE",
    "CampaignMemoryHub",
    "CampaignMemoryScope",
    "assert_safe_collection_name",
    "export_networkx_graph",
    "load_networkx_graph",
]
