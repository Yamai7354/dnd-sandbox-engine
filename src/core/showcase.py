"""Repeatable original sandbox showcase scenario: Saltwind Crossing (DND-021)."""

from __future__ import annotations

from typing import Any

from .campaign_state import DynamicClock
from .gameplay_actions import Merchant, MerchantListing, save_merchants
from .living_world import (
    FactionOperation,
    FactionState,
    NPCActor,
    QuestRecord,
    WorldSimulationState,
    save_living_world,
)
from .player_view import DiscoveryState, record_discovery, route_key, save_discovery
from .session_store import scoped_set
from .story_director import DirectorNotes, StoryFaction, StoryLocation, StoryNPC, StoryQuest

SHOWCASE_ID = "saltwind-crossing"


def seed_saltwind_showcase(db, campaign_id: str, world_id: str) -> dict[str, Any]:
    """Seed the deterministic Saltwind Crossing scenario into an isolated session."""
    notes = DirectorNotes(
        premise="Saltwind Crossing sits between rising tides and rival guilds competing for the harbor.",
        starting_location="Saltwind Square",
        locations=[
            StoryLocation(
                name="Saltwind Square",
                kind="settlement",
                description="Wind-scoured flagstones ringed by lantern posts and a cracked tide dial.",
                secret="A smuggler cellar opens beneath the dial.",
                connected_to=["Tidewatch Pier", "Lantern Foundry"],
            ),
            StoryLocation(
                name="Tidewatch Pier",
                kind="district",
                description="Weathered timber wharves where Harbor Guild crews shore up the seawall.",
                secret="One mooring chain is intentionally sawn halfway through.",
                connected_to=["Saltwind Square"],
            ),
            StoryLocation(
                name="Lantern Foundry",
                kind="district",
                description="Iron furnaces humming with blue oil flames and Foundry Keeper guards.",
                secret="The Keepers stockpile lamp oil to buy the pier after a flood.",
                connected_to=["Saltwind Square"],
            ),
        ],
        factions=[
            StoryFaction(name="Harbor Guild", goal="Keep the breakwater intact.", standing=0, secret="Out of timber reserves."),
            StoryFaction(name="Foundry Keepers", goal="Control harbor tolls.", standing=0, secret="Funding sabotage at the pier."),
        ],
        npcs=[
            StoryNPC(name="Mara Kell", role="Dock Steward", location="Tidewatch Pier", faction="Harbor Guild", motive="Save the breakwater.", secret="Owes the Foundry."),
            StoryNPC(name="Tomas Vorn", role="Foundry Factor", location="Lantern Foundry", faction="Foundry Keepers", motive="Force a buyout.", secret="Hired the saboteur."),
        ],
        quests=[
            StoryQuest(title="Repair the Breakwater", kind="story", summary="Help the Harbor Guild reinforce Tidewatch Pier before high tide.", stakes="The pier floods.", status="active"),
        ],
    )

    living = WorldSimulationState(
        world_time=0,
        rng_seed=2026,
        npc_actors=[
            NPCActor(npc_id="NPC-MARA", name="Mara Kell", role="Dock Steward", location="Tidewatch Pier", faction="Harbor Guild", goals=["Protect the breakwater"], knowledge=["Timber reserves are low"], resources=1),
            NPCActor(npc_id="NPC-TOMAS", name="Tomas Vorn", role="Foundry Factor", location="Lantern Foundry", faction="Foundry Keepers", goals=["Smuggle oil to profit from flooding"], knowledge=["Foundry furnaces are stocked"], resources=2),
        ],
        faction_states=[
            FactionState(
                faction_id="FAC-GUILD",
                name="Harbor Guild",
                goal="Reinforce the breakwater",
                standing=0,
                resources=2,
                operations=[FactionOperation(op_id="OP-SHORE", label="Shore Up Pier", goal="Prevent breach", target="Tidewatch Pier", resource_cost=1, required_progress=2)],
            ),
            FactionState(
                faction_id="FAC-FOUNDRY",
                name="Foundry Keepers",
                goal="Expand foundry tolls",
                standing=0,
                resources=3,
                operations=[FactionOperation(op_id="OP-BUYOUT", label="Leverage Flood", goal="Seize harbor rights", target="Saltwind Square", resource_cost=1, required_progress=2)],
            ),
        ],
        quest_records=[
            QuestRecord(
                quest_id="QST-BREAKWATER",
                title="Repair the Breakwater",
                kind="story",
                summary="Reinforce Tidewatch Pier before the tide hits.",
                status="active",
                deadline_time=120,
                related_entities=["FAC-GUILD", "NPC-MARA"],
                is_player_visible=True,
            ),
        ],
    )

    clocks = [
        DynamicClock(id="CLK-BREACH", label="Breakwater Breach", segments=2, filled=0, kind="threat", consequence="High tide floods Tidewatch Pier.", hidden=False),
    ]

    disc = DiscoveryState()
    record_discovery(disc, kind="location", key="Saltwind Square", label="Saltwind Square", source="showcase_seed")
    record_discovery(disc, kind="location", key="Tidewatch Pier", label="Tidewatch Pier", source="showcase_seed")
    record_discovery(disc, kind="route", key=route_key("Saltwind Square", "Tidewatch Pier"), label="Saltwind Square ↔ Tidewatch Pier", source="showcase_seed")
    record_discovery(disc, kind="npc", key="Mara Kell", label="Mara Kell", source="showcase_seed")
    record_discovery(disc, kind="faction", key="Harbor Guild", label="Harbor Guild", source="showcase_seed")
    record_discovery(disc, kind="quest", key="Repair the Breakwater", label="Repair the Breakwater", source="showcase_seed")

    merchants = {
        "MER-BRAM": Merchant(
            merchant_id="MER-BRAM",
            name="Old Bram",
            location="Saltwind Square",
            gold=150,
            listings=[
                MerchantListing(item_id="OIL-1", name="Storm Lantern", price=25, stock=2, item_category="utility", weight=1.0, slot="off_hand", stat_modifiers={"power": 1}),
                MerchantListing(item_id="AXE-1", name="Dock Axe", price=40, stock=1, item_category="weapon", weight=3.0, slot="main_hand", stat_modifiers={"attack": 2}, damage_dice="1d8"),
            ],
        )
    }

    scoped_set(db, campaign_id, world_id, "dm_director_notes", notes.model_dump(), commit=False)
    scoped_set(db, campaign_id, world_id, "player_location", "Saltwind Square", commit=False)
    scoped_set(db, campaign_id, world_id, "player_gold", 50, commit=False)
    scoped_set(db, campaign_id, world_id, "active_character", {"name": "Traveler", "level": 1, "hp": 20, "max_hp": 20, "ac": 12, "xp": 0, "dead": False}, commit=False)
    scoped_set(db, campaign_id, world_id, "dynamic_clocks", [c.model_dump() for c in clocks], commit=False)
    save_living_world(db, campaign_id, world_id, living, commit=False)
    save_discovery(db, campaign_id, world_id, disc, commit=False)
    save_merchants(db, campaign_id, world_id, merchants, commit=True)

    return {
        "showcase_id": SHOWCASE_ID,
        "campaign_id": campaign_id,
        "world_id": world_id,
        "starting_location": "Saltwind Square",
        "gold": 50,
        "factions": ["Harbor Guild", "Foundry Keepers"],
        "quest": "Repair the Breakwater",
    }
