"""
World State Engine Package (Graph-Native / MGL Integrated)
"""
from .schema import EntityType, WorldEntityBase, create_entity_id
from .manager import WorldStateManager
from .query import WorldQueryAPI
from .validation import WorldRuleValidator
from .metrics import MetricsAggregator
from .time_sim import TimeSimulation

__all__ = [
    "EntityType",
    "WorldEntityBase",
    "create_entity_id",
    "WorldStateManager",
    "WorldQueryAPI",
    "WorldRuleValidator",
    "MetricsAggregator",
    "TimeSimulation"
]
