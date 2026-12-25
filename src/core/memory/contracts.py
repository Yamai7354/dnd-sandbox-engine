"""Knowledge Graph contracts for the D&D sandbox engine.

Defines the canonical hub-and-spoke topology, namespace hierarchy, allowed
node/relation types, provenance rules, and source-document filtering flags
(so third-party rulesets remain opt-in).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Namespaces
# ---------------------------------------------------------------------------

HUB_NAMESPACE = "dnd:hub"
CATALOG_NAMESPACE = "dnd:catalog"


def world_namespace(world_id: str) -> str:
    return f"dnd:world:{_clean(world_id)}"


def campaign_namespace(campaign_id: str) -> str:
    return f"dnd:campaign:{_clean(campaign_id)}"


def npc_namespace(campaign_id: str, npc_id: str) -> str:
    return f"dnd:npc:{_clean(campaign_id)}:{_clean(npc_id)}"


def _clean(raw: str) -> str:
    out = "".join(ch if ch.isalnum() or ch in ("-", "_") else "-" for ch in (raw or "default").strip())
    return out.strip("-").lower() or "default"


def is_allowed_namespace(namespace: str) -> bool:
    """Every D&D KGK namespace must stay strictly under the ``dnd:`` prefix."""
    return bool(namespace) and namespace.startswith("dnd:")


# ---------------------------------------------------------------------------
# Node & Relation Types (aligned with the hub-and-spoke diagram)
# ---------------------------------------------------------------------------


class NodeType(StrEnum):
    HUB = "Hub"
    CATEGORY = "Category"
    WORLD = "World"
    FACTION = "Faction"
    NPC = "NPC"
    CHARACTER = "Character"
    ARCHETYPE = "Archetype"
    MONSTER = "Monster"
    EQUIPMENT = "Equipment"
    ITEM = "Item"
    WEAPON = "Weapon"
    ARMOR = "Armor"
    MAGIC = "Magic"
    SKILL = "Skill"
    CONDITION = "Condition"
    CLASS = "Class"
    RACE = "Race"
    FEAT = "Feat"
    BACKGROUND = "Background"
    QUEST = "Quest"
    PLAYER = "Player"
    EVENT = "Event"


class RelationType(StrEnum):
    HAS_WORLD = "has_world"
    HAS_CATEGORY = "has_category"
    BELONGS_TO = "belongs_to"
    INSTANCE_OF = "instance_of"
    MEMBER_OF = "member_of"
    LOCATED_IN = "located_in"
    ASSIGNED_TO = "assigned_to"
    HAS_QUEST = "has_quest"
    EQUIPPED_WITH = "equipped_with"
    KNOWS_SKILL = "knows_skill"
    KNOWS_MAGIC = "knows_magic"
    HAS_FACTION = "has_faction"
    HAS_NPC = "has_npc"
    HAS_CHARACTER = "has_character"
    USES_ABILITY = "uses_ability"
    INVOLVES = "involves"
    HAS_LORE = "has_lore"


# Categories connected directly beneath the hub/world skeleton
CATALOG_CATEGORIES: tuple[str, ...] = (
    "monsters",
    "equipment",
    "items",
    "weapons",
    "armor",
    "magic",
    "skills",
    "conditions",
    "classes",
    "races",
    "feats",
    "backgrounds",
    "archetypes",
)

WORLD_CATEGORIES: tuple[str, ...] = (
    "factions",
    "npcs",
    "characters",
    "quests",
    "quests:story",
    "quests:side",
    "quests:faction",
)


# ---------------------------------------------------------------------------
# Source / Edition Scoping (third-party sets are opt-in)
# ---------------------------------------------------------------------------

CORE_SOURCES: frozenset[str] = frozenset(
    {
        "aidedd",
        "roll20",
        "dndbeyond",
        "srd-2014",
        "srd-2024",
        "dnd-chars-unique",
        "seed",
    }
)

THIRD_PARTY_SOURCES: frozenset[str] = frozenset(
    {
        "a5e",
        "tob",
        "tob2",
        "tob3",
        "cc",
        "kp",
        "third-party",
    }
)


def is_source_enabled(
    source_document: str,
    *,
    include_third_party: bool = False,
    allowed_sources: set[str] | None = None,
) -> bool:
    """Return whether a catalog record's source document should be included.

    Uses a strict allowlist (``CORE_SOURCES``) when ``include_third_party=False``
    so prefixed Open5e keys like ``a5e-ag``, ``a5e-ddg``, ``toh``, and ``tdcs``
    are never accidentally seeded as core SRD content.
    """
    src = (source_document or "seed").strip().lower()
    if allowed_sources is not None:
        return src in {s.strip().lower() for s in allowed_sources}
    if include_third_party:
        return True
    return src in CORE_SOURCES


# ---------------------------------------------------------------------------
# Lightweight Contract Models
# ---------------------------------------------------------------------------


class KGNodeContract(BaseModel):
    """Canonical validated shape for a seeded or runtime KG entity."""

    model_config = ConfigDict(extra="allow")

    key: str = Field(min_length=1, description="Deterministic ID slug (e.g. monster:aarakocra)")
    label: str = Field(min_length=1, max_length=160)
    node_type: NodeType
    namespace: str
    source_document: str = Field(default="seed")
    is_third_party: bool = Field(default=False)
    properties: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        if not is_allowed_namespace(self.namespace):
            raise ValueError(
                f"Invalid KG namespace '{self.namespace}': all D&D nodes must use 'dnd:' prefix."
            )
        if not self.is_third_party and self.source_document.strip().lower() in THIRD_PARTY_SOURCES:
            self.is_third_party = True


class KGEdgeContract(BaseModel):
    """Canonical validated shape for a KG relationship statement."""

    model_config = ConfigDict(extra="allow")

    subject_key: str = Field(min_length=1)
    subject_label: str = Field(min_length=1, max_length=160)
    subject_type: NodeType
    relation: RelationType
    object_key: str = Field(min_length=1)
    object_label: str = Field(min_length=1, max_length=160)
    object_type: NodeType
    namespace: str
    source_document: str = Field(default="seed")
    properties: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        if not is_allowed_namespace(self.namespace):
            raise ValueError(
                f"Invalid KG namespace '{self.namespace}': all D&D edges must use 'dnd:' prefix."
            )
