
---

# 🧰 EPIC IG-1: Item Core System

> _“Define what an item is.”_

---

### 🎫 IG-1: Item Schema Definition

**Description:**  
Create the master JSON schema for all items.

**Acceptance Criteria:**

- Includes:
    
    - `id`, `name`, `type` (weapon, armor, utility)
        
    - `rarity`, `condition`
        
    - `origin` (civilization/faction)
        
    - `description`
        
- Supports extension fields for modules (weapon/armor/etc.)
    
- Compatible with World State Engine IDs
    

---

### 🎫 IG-2: Item Identity Generator

**Description:**  
Generate core identity fields for items.

**Acceptance Criteria:**

- Generates:
    
    - Name (context-aware)
        
    - Type
        
    - Rarity tier
        
- Names reflect:
    
    - Culture or faction origin
        
- No duplicate IDs
    

---

### 🎫 IG-3: Rarity System

**Description:**  
Define rarity tiers and their effects.

**Acceptance Criteria:**

- Tiers:
    
    - Common, Uncommon, Rare, Legendary
        
- Rarity influences:
    
    - Stat ranges
        
    - Narrative depth
        
    - Availability in world
        

---

---

# ⚔️ EPIC IG-2: Weapon Module

> _“Tools of conflict.”_

---

### 🎫 IG-10: Weapon Attribute Generator

**Description:**  
Generate weapon-specific attributes.

**Acceptance Criteria:**

- Includes:
    
    - Damage value
        
    - Damage type
        
    - Range (melee/ranged)
        
    - Weight / handling
        
- Balanced based on rarity
    

---

### 🎫 IG-11: Combat Behavior Model

**Description:**  
Define how weapons behave in combat systems.

**Acceptance Criteria:**

- Includes:
    
    - Attack speed
        
    - Accuracy modifier
        
    - Special effects (optional)
        
- Structured for DM agent usage
    

---

### 🎫 IG-12: Weapon Tradeoff System

**Description:**  
Ensure weapons include drawbacks.

**Acceptance Criteria:**

- Each weapon has at least one:
    
    - Limitation (weight, recharge, fragility)
        
- Prevents overpowered items
    

---

---

# 🛡️ EPIC IG-3: Armor Module

> _“Survival has a cost.”_

---

### 🎫 IG-20: Armor Attribute Generator

**Description:**  
Generate armor stats.

**Acceptance Criteria:**

- Includes:
    
    - Defense value
        
    - Resistance types
        
    - Weight
        
- Balanced across rarity tiers
    

---

### 🎫 IG-21: Mobility & Penalty System

**Description:**  
Apply movement or usability penalties.

**Acceptance Criteria:**

- Examples:
    
    - Heavy armor reduces speed
        
    - Advanced armor drains energy
        
- Must scale with protection level
    

---

---

# 🎒 EPIC IG-4: Utility Item Module

> _“Everything that isn’t a weapon… and often more interesting.”_

---

### 🎫 IG-30: Consumable Generator

**Description:**  
Generate one-time use items.

**Acceptance Criteria:**

- Includes:
    
    - Effect
        
    - Duration
        
    - Usage limit
        
- Examples:
    
    - Healing
        
    - Buffs
        
    - Temporary abilities
        

---

### 🎫 IG-31: Tool & Special Item Generator

**Description:**  
Generate reusable utility items.

**Acceptance Criteria:**

- Includes:
    
    - Function
        
    - Limitations
        
- Examples:
    
    - Lockpicks
        
    - Hacking tools
        
    - Ritual artifacts
        

---

---

# 🌍 EPIC IG-5: World Integration

> _“Items must obey reality.”_

---

### 🎫 IG-40: World Rule Compliance Checker

**Description:**  
Ensure items follow world laws.

**Acceptance Criteria:**

- Validates:
    
    - Magic constraints
        
    - Tech level
        
- Rejects invalid items
    

---

### 🎫 IG-41: Civilization & Faction Alignment

**Description:**  
Align items with their origin.

**Acceptance Criteria:**

- Items reflect:
    
    - Culture
        
    - Available resources
        
- No mismatched tech/themes
    

---

---

# 🧠 EPIC IG-6: Narrative Hooks

> _“Why does this item matter?”_

---

### 🎫 IG-50: Item Backstory Generator

**Description:**  
Generate short origin stories.

**Acceptance Criteria:**

- Includes:
    
    - Creator
        
    - Purpose
        
- Max 2–3 sentences (concise)
    

---

### 🎫 IG-51: Ownership & Conflict Hooks

**Description:**  
Attach narrative hooks to items.

**Acceptance Criteria:**

- Includes:
    
    - Who wants it
        
    - Who lost it
        
    - Why it matters
        
- Optional but encouraged
    

---

---

# 🔄 EPIC IG-7: Procedural Variation

> _“No two items feel the same.”_

---

### 🎫 IG-60: Material Generator

**Description:**  
Generate materials based on world context.

**Acceptance Criteria:**

- Materials reflect:
    
    - Region
        
    - Tech/magic level
        
- Affects stats and appearance
    

---

### 🎫 IG-61: Modification System

**Description:**  
Add upgrades or alterations.

**Acceptance Criteria:**

- Examples:
    
    - Reinforced plating
        
    - Overclocked circuits
        
- Must include tradeoffs
    

---

### 🎫 IG-62: Condition System

**Description:**  
Track wear and degradation.

**Acceptance Criteria:**

- States:
    
    - New, Used, Damaged, Broken
        
- Affects performance
    

---

---

# 🤖 EPIC IG-8: System Integration

> _“Make items usable by everything else.”_

---

### 🎫 IG-70: DM Agent Interface

**Description:**  
Provide structured item data to DM agent.

**Acceptance Criteria:**

- Includes:
    
    - Stats
        
    - Narrative hooks
        
- Token-efficient format
    

---

### 🎫 IG-71: Community Orchestrator Integration

**Description:**  
Allow items to influence world state.

**Acceptance Criteria:**

- Examples:
    
    - Weapon surplus → increased conflict
        
    - Rare items → faction interest
        
- Updates world state accordingly
    

---

---

# 🧪 EPIC IG-9: Economy & Distribution

> _“Where do items come from, and who has them?”_

---

### 🎫 IG-80: Item Distribution System

**Description:**  
Assign items to locations and factions.

**Acceptance Criteria:**

- Based on:
    
    - Wealth
        
    - Region
        
    - Faction control
        
- Prevents unrealistic availability
    

---

### 🎫 IG-81: Scarcity & Value Model

**Description:**  
Determine item value and rarity in-world.

**Acceptance Criteria:**

- Value influenced by:
    
    - Supply/demand
        
    - Region
        
- Dynamic adjustments supported
    

---

---

# 🧠 Phase Five Outcome

When this is done, you’ll have:

- Items that **fit your world**
    
- Items that **cause conflict**
    
- Items that **drive story**
    

---

# 🔥 Final Thought

At this point your system will have:

- World → structure
    
- Community → tension
    
- Character → decisions
    
- **Items → leverage**
    

And leverage is what turns:

> situations → consequences