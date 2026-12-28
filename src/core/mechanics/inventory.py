"""
GP-B10: Inventory Management
GP-B11: Equipment System
GP-B12: Carry Capacity System
"""
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field


class EquipmentSlot:
    HEAD = "head"
    CHEST = "chest"
    LEGS = "legs"
    FEET = "feet"
    MAIN_HAND = "main_hand"
    OFF_HAND = "off_hand"
    ACCESSORY_1 = "accessory_1"
    ACCESSORY_2 = "accessory_2"

    ALL_SLOTS = [HEAD, CHEST, LEGS, FEET, MAIN_HAND, OFF_HAND, ACCESSORY_1, ACCESSORY_2]


class InventoryItem(BaseModel):
    id: str
    name: str
    item_category: str = "utility"  # weapon, armor, utility
    weight: float = 1.0
    rarity: str = "Common"
    template_id: str | None = None
    provenance: str = ""
    equipped: bool = False
    slot: Optional[str] = None
    stat_modifiers: Dict[str, int] = Field(default_factory=dict)
    damage_dice: str = "1d6"  # weapons only, e.g. "1d8" for longsword


class InventoryEngine:
    """
    Manages the player's inventory, equipment slots, and carry capacity.
    """

    def __init__(self, max_weight: float = 150.0, max_slots: int = 30):
        self.items: List[InventoryItem] = []
        self.equipped: Dict[str, Optional[InventoryItem]] = {
            slot: None for slot in EquipmentSlot.ALL_SLOTS
        }
        self.max_weight = max_weight
        self.max_slots = max_slots

    # --- GP-B10: Inventory Management ---

    def add_item(self, item: InventoryItem) -> Dict[str, Any]:
        """Add an item to the inventory. Enforces capacity rules (GP-B12)."""
        current_weight = self.get_total_weight()
        if current_weight + item.weight > self.max_weight:
            return {"success": False, "reason": "Over weight limit", "current_weight": current_weight}
        if len(self.items) >= self.max_slots:
            return {"success": False, "reason": "Inventory full", "current_slots": len(self.items)}

        self.items.append(item)
        return {"success": True, "item": item.name, "total_items": len(self.items)}

    def remove_item(self, item_id: str) -> Dict[str, Any]:
        """Remove an item by ID. Unequips first if equipped."""
        target = self._find_item(item_id)
        if not target:
            return {"success": False, "reason": "Item not found"}

        if target.equipped:
            self.unequip_item(item_id)

        self.items = [i for i in self.items if i.id != item_id]
        return {"success": True, "removed": target.name}

    def get_inventory(self) -> Dict[str, Any]:
        """Return full inventory state."""
        return {
            "items": [i.model_dump() for i in self.items],
            "equipped": {k: v.model_dump() if v else None for k, v in self.equipped.items()},
            "total_weight": self.get_total_weight(),
            "max_weight": self.max_weight,
            "slots_used": len(self.items),
            "max_slots": self.max_slots,
        }

    # --- GP-B11: Equipment System ---

    def equip_item(self, item_id: str, slot: str) -> Dict[str, Any]:
        """
        Equip an item into a specific slot.
        If the slot is occupied, the existing item is unequipped first.
        """
        if slot not in EquipmentSlot.ALL_SLOTS:
            return {"success": False, "reason": f"Invalid slot: {slot}"}

        target = self._find_item(item_id)
        if not target:
            return {"success": False, "reason": "Item not in inventory"}

        # Unequip whatever is currently in that slot
        if self.equipped[slot] is not None:
            self.unequip_item(self.equipped[slot].id)

        target.equipped = True
        target.slot = slot
        self.equipped[slot] = target
        return {
            "success": True,
            "equipped": target.name,
            "slot": slot,
            "stat_modifiers": target.stat_modifiers,
        }

    def unequip_item(self, item_id: str) -> Dict[str, Any]:
        """Unequip an item, returning it to general inventory."""
        target = self._find_item(item_id)
        if not target or not target.equipped:
            return {"success": False, "reason": "Item not equipped"}

        slot = target.slot
        target.equipped = False
        target.slot = None
        if slot and self.equipped.get(slot) and self.equipped[slot].id == item_id:
            self.equipped[slot] = None

        return {"success": True, "unequipped": target.name, "freed_slot": slot}

    def get_active_modifiers(self) -> Dict[str, int]:
        """GP-B11: Calculate total stat modifiers from all equipped gear."""
        totals: Dict[str, int] = {}
        for item in self.equipped.values():
            if item is not None:
                for stat, mod in item.stat_modifiers.items():
                    totals[stat] = totals.get(stat, 0) + mod
        return totals

    # --- GP-B12: Carry Capacity ---

    def get_total_weight(self) -> float:
        return sum(i.weight for i in self.items)

    def get_remaining_capacity(self) -> Dict[str, Any]:
        return {
            "weight_remaining": round(self.max_weight - self.get_total_weight(), 2),
            "slots_remaining": self.max_slots - len(self.items),
        }

    # --- Helpers ---

    def _find_item(self, item_id: str) -> Optional[InventoryItem]:
        for item in self.items:
            if item.id == item_id:
                return item
        return None
