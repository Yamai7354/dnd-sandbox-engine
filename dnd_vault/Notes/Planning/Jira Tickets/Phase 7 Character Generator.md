# PHASE 7: Character Generator (Guided Creation System)

> _“Don’t ask the user to create a character. Walk them into becoming one.”_

---

# 🧠 High-Level Architecture

You want **three layers working together**:

### 1. 🎤 Interview Engine

Guides the player step-by-step (no blanks, no confusion)

### 2. 🧬 Character Builder Engine

Turns answers into structured data (D&D-style rules)

### 3. 🎴 Character Card Renderer

Outputs your MTG-style card + image

---

# 🔥 Core Design Philosophy

Instead of:

> “Fill this out”

You’re doing:

> “Let me ask you just enough to build something great”

And importantly:  
👉 It should **adapt questions based on answers**

---

# 🧩 Character Creation Flow (Step-by-Step)

This is your backbone.

---

## 🪪 Step 1: Core Concept (Light, Creative Entry Point)

**Goal:** Get the _vibe_ before stats

**Agent asks:**

- “What kind of character do you want to play?”
- “Any inspiration?” (optional)
- “Serious, chaotic, heroic, etc.?”

**Why first?**  
This influences EVERYTHING later.

---

## 🧬 Step 2: Race / Species

**Agent:**

- Suggests options based on world
- Explains differences simply

**Handles:**

- Stat modifiers
- Abilities

---

## ⚔️ Step 3: Class / Role

**Agent:**

- Recommends based on concept
- Explains playstyle

**Handles:**

- Core abilities
- Skill focus

---

## 🎯 Step 4: Stats (D&D Style)

You’ve got options here. I recommend:

👉 **Guided stat assignment**

Agent:

- Explains stats (briefly)
- Asks:
    - “Do you want to prioritize strength, intelligence, etc.?”

Then:

- Auto-assign OR allow tweak

---

## 🧠 Step 5: Background & Backstory

**Agent asks:**

- “Where did your character come from?”
- “What defining event shaped them?”

Then converts into:

- Traits
- motivations
- flaws

---

## ⚖️ Step 6: Alignment / Personality

Not just “good/evil”

**Agent builds:**

- Moral tendencies
- Decision style
- Personality traits

---

## 🎒 Step 7: Starting Equipment

**Agent:**

- Suggests gear based on:
    - class
    - world
- Lets user tweak

---

## 🧵 Step 8: Hooks & Relationships

This is where your system shines.

**Agent generates (with input):**

- Ally
- Rival
- Goal
- Secret (optional)

---

## 🧠 Step 9: Validation Pass

Agent checks:

- Missing info?
- Contradictions?
- World consistency?

If needed:  
👉 asks follow-ups

---

## 🎴 Step 10: Character Card Generation

Outputs:

- Card UI data
- Image prompt
- Full structured JSON

---

# 🏗️ Jira Roadmap

---

# 🎭 EPIC CG-1: Interview Engine

> _“Guide the player step-by-step.”_

---

### 🎫 CG-1: Question Flow Engine

**Description:**  
Control step-by-step character creation.

**Acceptance Criteria:**

- Sequential steps
- Tracks progress
- Prevents skipping required fields

---

### 🎫 CG-2: Adaptive Question System

**Description:**  
Adjust questions based on answers.

**Acceptance Criteria:**

- Suggests:
    - races
    - classes
- Skips irrelevant questions

---

### 🎫 CG-3: Clarification System

**Description:**  
Ask follow-ups when input is unclear.

**Acceptance Criteria:**

- Detect vague answers
- Generate targeted clarifying questions

---

---

# 🧬 EPIC CG-2: Character Builder Engine

> _“Turn answers into a playable character.”_

---

### 🎫 CG-10: Character Schema

**Description:**  
Define full character structure.

**Acceptance Criteria:**

- Includes:
    - stats
    - traits
    - equipment
    - relationships
- Compatible with gameplay systems

---

### 🎫 CG-11: Race & Class System

**Description:**  
Apply D&D-style rules.

**Acceptance Criteria:**

- Assign:
    - stat modifiers
    - abilities
- Configurable per world

---

### 🎫 CG-12: Stat Generation System

**Description:**  
Generate and assign stats.

**Acceptance Criteria:**

- Supports:
    - guided assignment
    - auto-generation
- Balanced distribution

---

### 🎫 CG-13: Backstory Processor

**Description:**  
Convert input into structured traits.

**Acceptance Criteria:**

- Extract:
    - motivations
    - flaws
    - beliefs

---

---

# 🎒 EPIC CG-3: Equipment Integration

---

### 🎫 CG-20: Starting Equipment Generator

**Description:**  
Assign initial gear.

**Acceptance Criteria:**

- Based on:
    - class
    - world rules
- Pulls from item system

---

---

# 🧩 EPIC CG-4: Narrative Hooks

---

### 🎫 CG-30: Relationship Generator

**Description:**  
Create allies/rivals.

**Acceptance Criteria:**

- At least:
    - 1 ally
    - 1 rival
- Tied to world factions

---

### 🎫 CG-31: Goal & Secret Generator

**Description:**  
Generate character motivations.

**Acceptance Criteria:**

- Includes:
    - short-term goal
    - long-term goal
    - optional secret

---

---

# 🎴 EPIC CG-5: Character Card Output

---

### 🎫 CG-40: Character Card Data Builder

**Description:**  
Prepare data for UI.

**Acceptance Criteria:**

- Includes:
    - stats
    - abilities
    - traits
    - equipment

---

### 🎫 CG-41: Character Image Prompt Generator

**Description:**  
Generate image prompt.

**Acceptance Criteria:**

- Reflects:
    - appearance
    - gear
    - world style

---

---

# 🧪 EPIC CG-6: Validation & Consistency

---

### 🎫 CG-50: Character Validator

**Description:**  
Ensure valid character.

**Acceptance Criteria:**

- No missing required fields
- No rule violations

---

### 🎫 CG-51: World Consistency Checker

**Description:**  
Ensure character fits world.

**Acceptance Criteria:**

- Matches:
    - tech level
    - culture
    - laws

---

---

# 🤖 EPIC CG-7: Integration Layer

---

### 🎫 CG-60: DM Agent Integration

**Description:**  
Provide character to DM.

**Acceptance Criteria:**

- Structured + summary output

---

### 🎫 CG-61: Gameplay System Integration

**Description:**  
Connect to gameplay systems.

**Acceptance Criteria:**

- Works with:
    - stats
    - inventory
    - combat