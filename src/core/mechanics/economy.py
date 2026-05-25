"""
GP-B20: Trading Interface
GP-B21: Dynamic Pricing Engine
"""
from typing import Dict, Any, List, Optional
from .inventory import InventoryItem


class DynamicPricingEngine:
    """
    GP-B21: Adjusts item prices based on supply, demand, region, and faction influence.
    """

    # Base price multipliers by rarity
    RARITY_MULTIPLIERS = {
        "Common": 1.0,
        "Uncommon": 2.5,
        "Rare": 6.0,
        "Legendary": 20.0,
    }

    def calculate_price(self, item: InventoryItem, region_supply: float = 1.0,
                        region_demand: float = 1.0, faction_discount: float = 0.0) -> int:
        """
        Calculate the dynamic price for an item.
        
        Args:
            item: The item to price
            region_supply: 0.5 (scarce) to 2.0 (abundant) — higher supply = lower price
            region_demand: 0.5 (unwanted) to 2.0 (coveted) — higher demand = higher price
            faction_discount: 0.0 to 0.5 — discount percentage from allied factions
        """
        base = item.weight * 10  # Base price scales with weight
        rarity_mult = self.RARITY_MULTIPLIERS.get(item.rarity, 1.0)

        # Supply/demand pressure
        market_mult = region_demand / max(region_supply, 0.1)

        raw_price = base * rarity_mult * market_mult
        discount = raw_price * min(faction_discount, 0.5)

        return max(1, round(raw_price - discount))


class TradingEngine:
    """
    GP-B20: Handles buy/sell transactions between the player and vendors.
    """

    def __init__(self):
        self.pricing = DynamicPricingEngine()
        self.player_gold: int = 100

    def get_vendor_inventory(self, vendor_items: List[InventoryItem],
                             region_supply: float = 1.0, region_demand: float = 1.0,
                             faction_discount: float = 0.0) -> List[Dict[str, Any]]:
        """List vendor items with dynamically calculated prices."""
        listings = []
        for item in vendor_items:
            price = self.pricing.calculate_price(
                item, region_supply, region_demand, faction_discount
            )
            listings.append({
                "id": item.id,
                "name": item.name,
                "category": item.item_category,
                "rarity": item.rarity,
                "price": price,
                "weight": item.weight,
            })
        return listings

    def buy_item(self, item: InventoryItem, price: int) -> Dict[str, Any]:
        """Purchase an item from a vendor."""
        if self.player_gold < price:
            return {"success": False, "reason": "Not enough gold", "gold": self.player_gold, "price": price}

        self.player_gold -= price
        return {
            "success": True,
            "purchased": item.name,
            "price_paid": price,
            "gold_remaining": self.player_gold,
        }

    def sell_item(self, item: InventoryItem, region_supply: float = 1.0,
                  region_demand: float = 1.0) -> Dict[str, Any]:
        """Sell an item. Sell price is 50% of calculated market value."""
        market_price = self.pricing.calculate_price(item, region_supply, region_demand)
        sell_price = max(1, market_price // 2)

        self.player_gold += sell_price
        return {
            "success": True,
            "sold": item.name,
            "gold_earned": sell_price,
            "gold_remaining": self.player_gold,
        }
