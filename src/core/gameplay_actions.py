"""Atomic trade, rest, and encounter resolution actions (P3: DND-019 & DND-020)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from .campaign_state import DynamicClock
from .living_world import WorldEvent, advance_world_time, load_living_world, save_living_world
from .mechanics.inventory import InventoryEngine, InventoryItem
from .session_store import scoped_get, scoped_set


# ── Merchants & Trade (DND-019) ──────────────────────────────────────────────

class MerchantListing(BaseModel):
    item_id: str
    name: str
    price: int = Field(ge=0)
    stock: int = Field(default=1, ge=0)
    item_category: str = "utility"
    weight: float = 1.0
    slot: str | None = None
    stat_modifiers: dict[str, int] = Field(default_factory=dict)
    damage_dice: str = "1d6"


class Merchant(BaseModel):
    merchant_id: str
    name: str
    location: str = ""
    gold: int = 200
    listings: list[MerchantListing] = Field(default_factory=list)


def load_merchants(db, campaign_id: str, world_id: str) -> dict[str, Merchant]:
    raw = scoped_get(db, campaign_id, world_id, "merchants", {}) or {}
    out: dict[str, Merchant] = {}
    if isinstance(raw, dict):
        for mid, payload in raw.items():
            try:
                out[mid] = Merchant.model_validate(payload)
            except Exception:
                continue
    return out


def save_merchants(db, campaign_id: str, world_id: str, merchants: dict[str, Merchant], *, commit: bool = True) -> None:
    scoped_set(db, campaign_id, world_id, "merchants", {k: v.model_dump() for k, v in merchants.items()}, commit=commit)


def execute_purchase(
    *,
    merchants: dict[str, Merchant],
    inventory: InventoryEngine,
    player_gold: int,
    merchant_id: str,
    item_id: str,
    processed_ids: list[str],
    action_id: str = "",
) -> tuple[bool, int, str]:
    """Atomically validate funds, stock, and capacity before mutating trade state."""
    if action_id and action_id in processed_ids:
        return True, player_gold, "duplicate_ignored"
    merchant = merchants.get(merchant_id)
    if merchant is None:
        return False, player_gold, f"Merchant '{merchant_id}' not found."
    listing = next((l for l in merchant.listings if l.item_id == item_id), None)
    if listing is None:
        return False, player_gold, f"Item '{item_id}' not sold by {merchant.name}."
    if listing.stock <= 0:
        return False, player_gold, f"{listing.name} is out of stock."
    if player_gold < listing.price:
        return False, player_gold, f"Insufficient gold: need {listing.price}, have {player_gold}."

    item = InventoryItem(
        id=f"{listing.item_id}-{uuid.uuid4().hex[:4].upper()}",
        template_id=listing.item_id,
        provenance=f"purchase:{merchant_id}",
        name=listing.name,
        item_category=listing.item_category,
        weight=listing.weight,
        slot=listing.slot,
        stat_modifiers=dict(listing.stat_modifiers),
        damage_dice=listing.damage_dice,
    )
    add_res = inventory.add_item(item)
    if not add_res.get("success"):
        return False, player_gold, str(add_res.get("reason") or "Inventory full.")

    new_gold = player_gold - listing.price
    listing.stock -= 1
    merchant.gold += listing.price
    if action_id:
        processed_ids.append(action_id)
    return True, new_gold, f"Purchased {listing.name} for {listing.price}g."


def execute_sale(
    *,
    merchants: dict[str, Merchant],
    inventory: InventoryEngine,
    player_gold: int,
    merchant_id: str,
    item_id: str,
    price: int,
) -> tuple[bool, int, str]:
    merchant = merchants.get(merchant_id)
    if merchant is None:
        return False, player_gold, f"Merchant '{merchant_id}' not found."
    if price < 0:
        return False, player_gold, "Sale price cannot be negative."
    if merchant.gold < price:
        return False, player_gold, f"{merchant.name} cannot afford {price}g."
    res = inventory.remove_item(item_id)
    if not res.get("success"):
        return False, player_gold, str(res.get("reason") or "Item not owned.")
    merchant.gold -= price
    return True, player_gold + price, f"Sold {res.get('removed', item_id)} for {price}g."


# ── Encounters & Progression (DND-020) ───────────────────────────────────────

class EncounterOutcomeResult(BaseModel):
    encounter_id: str
    mode: Literal["narrative", "structured"]
    outcome: Literal["victory", "flee", "defeat"]
    xp_awarded: int = 0
    gold_awarded: int = 0
    damage_taken: int = 0
    equipment_bonus: int = 0
    hp: int = 0
    max_hp: int = 20
    player_dead: bool = False
    already_resolved: bool = False


def compute_equipment_bonus(inventory: InventoryEngine) -> int:
    """Sum numeric attack/power modifiers from currently equipped items."""
    bonus = 0
    for item in inventory.equipped.values():
        if item is not None:
            for k in ("attack", "damage", "strength", "dexterity", "power"):
                bonus += int(item.stat_modifiers.get(k, 0) or 0)
    return bonus


def resolve_encounter(
    *,
    encounter_id: str,
    mode: Literal["narrative", "structured"],
    outcome: Literal["victory", "flee", "defeat"],
    character: dict[str, Any],
    inventory: InventoryEngine,
    player_gold: int,
    resolved_encounter_ids: list[str],
    xp_reward: int = 50,
    gold_reward: int = 0,
    damage_on_fail: int = 5,
    plot_armor: bool = False,
) -> tuple[EncounterOutcomeResult, dict[str, Any], int]:
    """Resolve an encounter outcome exactly once, applying equipment bonus and progression."""
    char = dict(character or {"name": "Adventurer", "level": 1, "hp": 20, "max_hp": 20, "xp": 0})
    max_hp = int(char.get("max_hp") or 20)
    hp = int(char["hp"]) if char.get("hp") is not None else max_hp
    eq_bonus = compute_equipment_bonus(inventory)

    if encounter_id in resolved_encounter_ids:
        return (
            EncounterOutcomeResult(
                encounter_id=encounter_id,
                mode=mode,
                outcome=outcome,
                equipment_bonus=eq_bonus,
                hp=hp,
                max_hp=max_hp,
                player_dead=bool(char.get("dead", False)),
                already_resolved=True,
            ),
            char,
            player_gold,
        )

    xp_gained = 0
    gold_gained = 0
    dmg = 0
    if outcome == "victory":
        xp_gained = max(0, int(xp_reward))
        gold_gained = max(0, int(gold_reward))
        char["xp"] = int(char.get("xp") or 0) + xp_gained
        player_gold += gold_gained
    elif outcome == "flee":
        dmg = 0 if plot_armor else max(0, int(damage_on_fail // 2))
    elif outcome == "defeat":
        dmg = 0 if plot_armor else max(0, int(damage_on_fail))

    if dmg > 0:
        hp = max(0, hp - dmg)
        char["hp"] = hp
        char["dead"] = hp <= 0
    else:
        char["hp"] = hp

    resolved_encounter_ids.append(encounter_id)
    return (
        EncounterOutcomeResult(
            encounter_id=encounter_id,
            mode=mode,
            outcome=outcome,
            xp_awarded=xp_gained,
            gold_awarded=gold_gained,
            damage_taken=dmg,
            equipment_bonus=eq_bonus,
            hp=hp,
            max_hp=max_hp,
            player_dead=bool(char.get("dead", False)),
            already_resolved=False,
        ),
        char,
        player_gold,
    )
