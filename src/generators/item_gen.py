import json
from typing import Dict, Any, Optional, List
from core.llm_client import ModelRouter
from core.world_state.manager import WorldStateManager
from core.world_state.schema import create_entity_id, EntityType

# IG-60: Material system — each material carries stat deltas applied on top of the base item
MATERIALS: Dict[str, Dict[str, Any]] = {
    "iron": {
        "description": "Common worked iron — reliable, heavy, prone to rust.",
        "weapon_damage_bonus": 0,
        "armor_defense_bonus": 0,
        "weight_multiplier": 1.0,
        "value_multiplier": 1.0,
        "rarity_floor": "Common",
    },
    "steel": {
        "description": "Tempered steel — superior to iron, the adventurer's standard.",
        "weapon_damage_bonus": 1,
        "armor_defense_bonus": 1,
        "weight_multiplier": 1.0,
        "value_multiplier": 1.5,
        "rarity_floor": "Common",
    },
    "darkwood": {
        "description": "Wood from cursed forests — light and supernaturally resilient.",
        "weapon_damage_bonus": 0,
        "armor_defense_bonus": 0,
        "weight_multiplier": 0.6,
        "value_multiplier": 1.8,
        "rarity_floor": "Uncommon",
        "special": "Immune to mundane rot and flame.",
    },
    "bone": {
        "description": "Shaped from the remains of large creatures — unsettling but effective.",
        "weapon_damage_bonus": 0,
        "armor_defense_bonus": -1,
        "weight_multiplier": 0.8,
        "value_multiplier": 0.9,
        "rarity_floor": "Common",
        "special": "Undead will not target the bearer preferentially.",
    },
    "mithril": {
        "description": "Rare elven-mined silver metal — impossibly light, supernaturally strong.",
        "weapon_damage_bonus": 2,
        "armor_defense_bonus": 2,
        "weight_multiplier": 0.5,
        "value_multiplier": 5.0,
        "rarity_floor": "Rare",
        "special": "Armor made of mithril imposes no stealth disadvantage.",
    },
    "obsidian": {
        "description": "Volcanic glass — razor-edged but brittle under heavy impact.",
        "weapon_damage_bonus": 2,
        "armor_defense_bonus": 0,
        "weight_multiplier": 0.9,
        "value_multiplier": 2.0,
        "rarity_floor": "Uncommon",
        "special": "On a critical hit, roll damage twice. On a fumble, the weapon gains the Damaged condition.",
    },
    "shadowsteel": {
        "description": "Alloy forged in magical darkness — absorbs light, deadens sound.",
        "weapon_damage_bonus": 1,
        "armor_defense_bonus": 1,
        "weight_multiplier": 0.85,
        "value_multiplier": 4.0,
        "rarity_floor": "Rare",
        "special": "Advantage on stealth checks while wearing or wielding.",
    },
}

# IG-61: Modification types — upgrades that can be applied to existing items
MODIFICATIONS: Dict[str, Dict[str, Any]] = {
    "sharpened": {
        "description": "Edges re-ground to a finer angle. Applies to weapons only.",
        "applies_to": ["weapon"],
        "weapon_damage_bonus": 1,
        "note": "Effect lost if the weapon gains the Damaged condition.",
    },
    "reinforced": {
        "description": "Additional bracing added to weak points. Applies to armor only.",
        "applies_to": ["armor"],
        "armor_defense_bonus": 1,
        "weight_delta": 0.5,
    },
    "balanced": {
        "description": "Weight redistributed for optimal handling. Applies to weapons.",
        "applies_to": ["weapon"],
        "note": "Advantage on attacks made after a move action.",
    },
    "masterwork": {
        "description": "Reforged by a master smith — tighter tolerances, finer finish.",
        "applies_to": ["weapon", "armor"],
        "weapon_damage_bonus": 1,
        "armor_defense_bonus": 1,
        "rarity_upgrade": True,
        "note": "Rarity improves by one tier if not already Legendary.",
    },
    "runed": {
        "description": "Inscribed with stabilizing runes that resist dispelling magic.",
        "applies_to": ["weapon", "armor", "utility"],
        "note": "The item cannot be disenchanted or suppressed by dispel magic effects.",
    },
    "weighted": {
        "description": "Additional mass added to the striking surface. Weapons only.",
        "applies_to": ["weapon"],
        "weapon_damage_bonus": 1,
        "weight_delta": 1.0,
        "note": "Heavy property added — cannot be used for finesse attacks.",
    },
    "enchanted_edge": {
        "description": "A minor elemental enchantment bound to the striking surface.",
        "applies_to": ["weapon"],
        "note": "Deals an additional 1d4 of a chosen elemental type (fire, cold, or lightning) on hit.",
        "rarity_upgrade": True,
    },
}


class ItemGenerator:
    """
    Handling Epic IG-1 to IG-61: The Item Core System + Material + Modification layers.
    """
    def __init__(self, state_manager: WorldStateManager):
        self.router = ModelRouter()
        self.state_manager = state_manager

    async def generate_item(self, category: str, origin_context: str, owner_id: Optional[str] = None) -> Optional[str]:
        """
        Produces a dynamically balanced Item, Weapon, or Armor.
        Category: 'weapon', 'armor', or 'utility'.
        """
        prompt = f"""
        Generate a unique fantasy {category} originating from the following context:
        Origin Context: {origin_context}
        
        Ensure mechanics are properly balanced.
        - Weapons MUST have tradeoffs (heavy, slow).
        - Armor MUST have mobility penalties if heavy.
        - Utility items MUST have usage limits or charges.
        
        Provide a strictly formatted JSON response containing:
        - "name": Context-aware name
        - "rarity": Common, Uncommon, Rare, Legendary
        - "condition": New, Used, Damaged, Broken
        - "description": Visual and historical description
        - "narrative_hook": 2 sentences explaining who made it and why
        
        If category is weapon:
        - "damage_value": e.g., 'High', 'Moderate', 'Low' (Semantic Tags)
        - "damage_type": e.g., 'slashing'
        - "tradeoffs": list of strings
        
        If category is armor:
        - "defense_value": e.g., 'High Defense', 'Moderate Defense' (Semantic Tags)
        - "mobility_penalty": e.g., 'disadvantage on stealth'
        
        If category is utility:
        - "effect": what it does
        - "charges": integer limit
        """
        
        system_prompt = "You are a D&D Item Forger. You return strictly formatted JSON mapping directly to the requested fields."
        
        try:
            # We use story model (Desktop) for robust narrative + stats blending
            res = await self.router.generate_text(prompt, task_type="story", system_prompt=system_prompt)
            clean_json = res.strip().replace("```json", "").replace("```", "")
            item_data = json.loads(clean_json)
            
            item_id = create_entity_id(EntityType.ITEM)
            patch = {
                "id": item_id,
                "entity_type": EntityType.ITEM.value,
                "item_category": category,
                "name": item_data.get("name"),
                "rarity": item_data.get("rarity"),
                "condition": item_data.get("condition", "Used"),
                "description": item_data.get("description"),
                "narrative_hook": item_data.get("narrative_hook"),
                "origin_faction": origin_context,
            }
            
            if category == "weapon":
                patch.update({
                    "damage_value": item_data.get("damage_value", "Low"),
                    "damage_type": item_data.get("damage_type", "bludgeoning"),
                    "tradeoffs": item_data.get("tradeoffs", []),
                })
            elif category == "armor":
                patch.update({
                    "defense_value": item_data.get("defense_value", "Low Defense"),
                    "mobility_penalty": item_data.get("mobility_penalty", "none"),
                })
            elif category == "utility":
                patch.update({
                    "effect": item_data.get("effect", ""),
                    "charges": item_data.get("charges", 1),
                })
                
            # Submit to Neo4j Graph
            # IG-80 Distribution: Assign to parent owner if provided
            await self.state_manager.apply_patch(
                item_id, 
                patch, 
                parent_id=owner_id, 
                event_type="item_created", 
                description=f"Generated {category}: {patch['name']}"
            )
            
            # Note: For IG-80 edges, we explicitly designate this as a [:POSSESSES] relationship 
            # instead of a generic containment node when bridging to the user's Knowledge Graph Lib.
            
            return item_id
            
        except Exception as e:
            print(f"Item Generator error: {e}")
            return None

    async def generate_material_item(self, category: str, material: str,
                                     origin_context: str, owner_id: Optional[str] = None) -> Optional[dict]:
        """
        IG-60: Generate an item from a specific material.
        Returns the full item dict (not just the ID) so the route can surface material info to the UI.
        """
        mat = MATERIALS.get(material)
        if not mat:
            return None

        mat_description = mat["description"]
        special_note = mat.get("special", "")
        item_id = await self.generate_item(
            category=category,
            origin_context=f"{origin_context} — crafted from {material} ({mat_description})",
            owner_id=owner_id,
        )
        if not item_id:
            return None

        # Fetch the generated node and apply material modifiers
        rows = self.state_manager._run_cypher(
            "MATCH (n {id: $id}) RETURN properties(n) AS props", id=item_id
        )
        if not rows:
            return None

        props = dict(rows[0]["props"])
        props["material"] = material
        props["material_description"] = mat_description
        if special_note:
            props["material_special"] = special_note

        # Apply numeric deltas — store as canonical combat-facing fields
        rarity_order = ["Common", "Uncommon", "Rare", "Legendary"]
        patch_fields: Dict[str, Any] = {
            "material": material,
            "material_description": mat_description,
        }
        if special_note:
            patch_fields["material_special"] = special_note

        if category == "weapon":
            bonus = mat.get("weapon_damage_bonus", 0)
            if bonus:
                props["damage_bonus"] = props.get("damage_bonus", 0) + bonus
                patch_fields["damage_bonus"] = props["damage_bonus"]

        if category == "armor":
            bonus = mat.get("armor_defense_bonus", 0)
            if bonus:
                props["defense_bonus"] = props.get("defense_bonus", 0) + bonus
                patch_fields["defense_bonus"] = props["defense_bonus"]

        # Apply weight multiplier
        weight_mult = mat.get("weight_multiplier", 1.0)
        if weight_mult != 1.0:
            new_weight = round(props.get("weight", 1.0) * weight_mult, 2)
            props["weight"] = new_weight
            patch_fields["weight"] = new_weight

        # Rarity floor
        current_rarity = props.get("rarity", "Common")
        floor = mat.get("rarity_floor", "Common")
        if rarity_order.index(floor) > rarity_order.index(current_rarity):
            props["rarity"] = floor
        patch_fields["rarity"] = props["rarity"]

        await self.state_manager.apply_patch(
            item_id, patch_fields,
            event_type="update",
            description=f"Material applied: {material}."
        )
        return props

    async def apply_modification(self, item_id: str, modification_type: str) -> Optional[dict]:
        """
        IG-61: Apply a modification to an existing item.
        Reads current item from Neo4j, validates applicability, patches with modifier deltas.
        """
        mod = MODIFICATIONS.get(modification_type)
        if not mod:
            return {"error": f"Unknown modification: {modification_type}"}

        rows = self.state_manager._run_cypher(
            "MATCH (n {id: $id}) RETURN properties(n) AS props", id=item_id
        )
        if not rows:
            return {"error": "Item not found"}

        props = dict(rows[0]["props"])
        category = props.get("item_category", "")

        if category not in mod["applies_to"]:
            return {"error": f"'{modification_type}' cannot be applied to {category} items"}

        # Already has this mod?
        existing_mods: List[str] = props.get("modifications", [])
        if isinstance(existing_mods, str):
            try:
                existing_mods = json.loads(existing_mods)
            except Exception:
                existing_mods = []
        if modification_type in existing_mods:
            return {"error": f"'{modification_type}' is already applied to this item"}

        patch: Dict[str, Any] = {}
        rarity_order = ["Common", "Uncommon", "Rare", "Legendary"]

        if mod.get("weapon_damage_bonus"):
            # Always accumulate into the single canonical damage_bonus field
            patch["damage_bonus"] = props.get("damage_bonus", 0) + mod["weapon_damage_bonus"]
        if mod.get("armor_defense_bonus"):
            patch["defense_bonus"] = props.get("defense_bonus", 0) + mod["armor_defense_bonus"]
        if mod.get("weight_delta"):
            patch["weight"] = props.get("weight", 1.0) + mod["weight_delta"]
        if mod.get("rarity_upgrade"):
            current = props.get("rarity", "Common")
            idx = rarity_order.index(current) if current in rarity_order else 0
            patch["rarity"] = rarity_order[min(idx + 1, len(rarity_order) - 1)]
        if mod.get("note"):
            patch["modification_note"] = mod["note"]

        existing_mods.append(modification_type)
        patch["modifications"] = json.dumps(existing_mods)

        await self.state_manager.apply_patch(
            item_id, patch,
            event_type="update",
            description=f"Modification applied: {modification_type}."
        )
        props.update(patch)
        props["modifications"] = existing_mods
        return {
            "item_id": item_id,
            "modification": modification_type,
            "description": mod["description"],
            "note": mod.get("note", ""),
            "updated_properties": props,
        }

    @staticmethod
    def list_materials() -> List[dict]:
        """Return available materials with their descriptions for UI display."""
        return [{"id": k, **v} for k, v in MATERIALS.items()]

    @staticmethod
    def list_modifications() -> List[dict]:
        """Return available modifications for UI display."""
        return [{"id": k, **v} for k, v in MODIFICATIONS.items()]
