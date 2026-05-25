from enum import Enum
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import uuid

class EntityType(str, Enum):
    WORLD = "world"
    CONTINENT = "continent"
    COUNTRY = "country"
    DISTRICT = "district"
    SETTLEMENT = "settlement"
    CIVILIZATION = "civilization"
    FACTION = "faction"
    DUNGEON = "dungeon"
    SECRET = "secret"
    GLOBAL_RESOURCE = "global_resource"
    QUEST_OPPORTUNITY = "quest_opportunity"
    ITEM = "item"
    CHARACTER = "character"
    STORY_ARC = "story_arc"
    NPC = "npc"
    MONSTER = "monster"

def create_entity_id(entity_type: EntityType) -> str:
    prefix = {
        EntityType.WORLD: "WLD",
        EntityType.CONTINENT: "CNT",
        EntityType.COUNTRY: "CTY",
        EntityType.DISTRICT: "DST",
        EntityType.SETTLEMENT: "STL",
        EntityType.CIVILIZATION: "CIV",
        EntityType.FACTION: "FAC",
        EntityType.DUNGEON: "DGN",
        EntityType.SECRET: "SEC",
        EntityType.GLOBAL_RESOURCE: "RES",
        EntityType.QUEST_OPPORTUNITY: "QOP",
        EntityType.ITEM: "ITM",
        EntityType.CHARACTER: "CHR",
        EntityType.STORY_ARC: "ARC",
        EntityType.NPC: "NPC",
        EntityType.MONSTER: "MON",
    }.get(entity_type, "ENT")
    
    unique_part = uuid.uuid4().hex[:8].upper()
    return f"{prefix}-{unique_part}"

class Coordinates(BaseModel):
    x: float = 0.0
    y: float = 0.0

class WorldEntityBase(BaseModel):
    id: str
    name: str
    entity_type: EntityType
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    coordinates: Coordinates = Field(default_factory=Coordinates)
    
    # Base stability/tension system (WS-40/41 metrics baseline)
    stability: int = Field(default=50, ge=0, le=100)
    tension: int = Field(default=50, ge=0, le=100)

class WorldSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.WORLD
    seed: Optional[str] = None
    tone: Optional[str] = None
    magic_level: Optional[str] = None
    tech_level: Optional[str] = None
    schema_version: str = "1.0.0"

class ContinentSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.CONTINENT
    climate: Optional[str] = None
    theme: Optional[str] = None

class CountrySchema(WorldEntityBase):
    entity_type: EntityType = EntityType.COUNTRY
    government_type: Optional[str] = None
    culture: Optional[str] = None

class DistrictSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.DISTRICT

class SettlementSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.SETTLEMENT
    population: int = 0
    purpose: Optional[str] = None
    resources: Dict[str, Any] = Field(default_factory=dict)
    wealth_distribution: Optional[str] = None
    threat_level: int = Field(default=0, ge=0, le=100)

class CivilizationSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.CIVILIZATION
    origin: Optional[str] = None
    beliefs: List[str] = Field(default_factory=list)

class FactionSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.FACTION
    influence: int = Field(default=50, ge=0, le=100)
    primary_goal: Optional[str] = None
    secondary_goal: Optional[str] = None
    aggression_level: int = Field(default=50, ge=0, le=100)
    risk_tolerance: int = Field(default=50, ge=0, le=100)
    preferred_tactics: List[str] = Field(default_factory=list)

class QuestOpportunitySchema(WorldEntityBase):
    entity_type: EntityType = EntityType.QUEST_OPPORTUNITY
    who_involved: List[str] = Field(default_factory=list)
    what_needed: str = ""
    why_matters: str = ""
    priority: int = 1
    status: str = "open"

class ItemSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.ITEM
    item_category: str = "utility" # weapon, armor, utility
    rarity: str = "Common"
    condition: str = "New"
    origin_faction: Optional[str] = None
    value: int = Field(default=10, ge=0)
    narrative_hook: Optional[str] = None
    creator: Optional[str] = None

class WeaponSchema(ItemSchema):
    item_category: str = "weapon"
    damage_value: str = "Low"
    damage_type: str = "bludgeoning"
    range_type: str = "melee"
    attack_speed: str = "medium"
    tradeoffs: List[str] = Field(default_factory=list)
    combat_behavior: Optional[str] = None

class ArmorSchema(ItemSchema):
    item_category: str = "armor"
    defense_value: str = "Low Defense"
    resistances: List[str] = Field(default_factory=list)
    mobility_penalty: str = "none"

class UtilitySchema(ItemSchema):
    item_category: str = "utility"
    effect: str = ""
    duration: str = "instant"
    charges: int = 1

# --- GEN-1: Character ---
class CharacterStats(BaseModel):
    strength: str = "Average"
    dexterity: str = "Average"
    constitution: str = "Average"
    intelligence: str = "Average"
    wisdom: str = "Average"
    charisma: str = "Average"

class CharacterSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.CHARACTER
    race: str = "Human"
    character_class: str = "Fighter"
    level: int = 1
    stats: CharacterStats = Field(default_factory=CharacterStats)
    hp: str = "Average"
    ac: str = "Low Defense"
    alignment: str = "True Neutral"
    backstory: Optional[str] = None
    traits: List[str] = Field(default_factory=list)
    bonds: List[str] = Field(default_factory=list)
    flaws: List[str] = Field(default_factory=list)
    faction_id: Optional[str] = None
    settlement_id: Optional[str] = None

# --- GEN-2: Story Arc ---
class StoryArcSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.STORY_ARC
    act: int = 1  # 1, 2, or 3
    theme: str = ""
    key_npcs: List[str] = Field(default_factory=list)
    tension_trigger: Optional[str] = None
    resolution_type: Optional[str] = None
    status: str = "active"  # active, resolved, abandoned

# --- GEN-3: NPC & Monster ---
class NPCSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.NPC
    race: str = "Human"
    character_class: Optional[str] = None
    occupation: str = "Commoner"
    disposition: str = "Neutral"  # Friendly, Neutral, Hostile, Fearful
    dialogue_style: Optional[str] = None
    quest_hooks: List[str] = Field(default_factory=list)
    faction_id: Optional[str] = None
    settlement_id: Optional[str] = None

class MonsterSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.MONSTER
    monster_type: str = "Beast"  # Beast, Undead, Fiend, Aberration, etc.
    challenge_rating: str = "Low"  # Semantic: Low, Medium, High, Deadly
    abilities: List[str] = Field(default_factory=list)
    loot_table: List[str] = Field(default_factory=list)  # Item IDs
    behavior_pattern: str = "aggressive"  # aggressive, defensive, ambush, territorial

# --- GEN-4: Faction (extended) ---
class GuildSchema(WorldEntityBase):
    entity_type: EntityType = EntityType.FACTION
    guild_type: str = "merchant"  # merchant, military, arcane, religious, thieves
    leader_npc_id: Optional[str] = None
    headquarters_id: Optional[str] = None
    membership_requirements: Optional[str] = None
    resources: Dict[str, Any] = Field(default_factory=dict)
    reputation_with_player: int = Field(default=50, ge=0, le=100)
    influence: int = Field(default=50, ge=0, le=100)
    primary_goal: Optional[str] = None
    secondary_goal: Optional[str] = None
    aggression_level: int = Field(default=50, ge=0, le=100)
    preferred_tactics: List[str] = Field(default_factory=list)
