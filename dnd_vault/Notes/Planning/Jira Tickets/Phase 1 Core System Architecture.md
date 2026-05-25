## 🎯 EPIC-1: Core System Setup

---

### 🟩 TICKET-1: Install Core Dependencies

**Type:** Task  
**Priority:** High

**Description:**  
Install and verify all required software for the local AI system.

**Acceptance Criteria:**

- Python 3.10+ installed
- LM Studio installed and launches
- Obsidian installed
- `pip install fastapi uvicorn requests python-dotenv` completes successfully

**Definition of Done:**

- All tools open without errors
- Python packages import without errors

---

### 🟩 TICKET-2: Configure LM Studio Local API

**Type:** Task  
**Priority:** High

**Description:**  
Download a model and enable local server mode.

**Acceptance Criteria:**

- Model downloaded (7B recommended)
- Local server mode enabled
- Endpoint responds at:
    
    http://localhost:1234/v1/chat/completions
    

**Definition of Done:**

- Test request returns a valid AI response

---

## 🧠 EPIC-2: Backend API (FastAPI Core)

---

### 🟦 TICKET-3: Create FastAPI Project Skeleton

**Type:** Task  
**Priority:** High

**Description:**  
Set up initial FastAPI app structure.

**Acceptance Criteria:**

- `main.py` created
- Basic FastAPI app runs via:
    
    uvicorn main:app --reload
    
- Root endpoint `/` returns test message

**Definition of Done:**

- Server runs locally without errors

---

### 🟦 TICKET-4: Implement LM Studio Query Function

**Type:** Task  
**Priority:** High

**Description:**  
Create function to send prompts to LM Studio and receive responses.

**Acceptance Criteria:**

- POST request to LM Studio endpoint works
- Response parsed correctly
- Errors handled gracefully

**Definition of Done:**

- Function returns valid AI-generated text

---

### 🟦 TICKET-5: Create `/ask` Endpoint

**Type:** Task  
**Priority:** High

**Description:**  
Expose API endpoint for player interaction.

**Acceptance Criteria:**

- Endpoint `/ask?question=...` works
- Returns AI response JSON
- Handles empty input safely

**Definition of Done:**

- Can send input via browser and receive response

---

## 📚 EPIC-3: World Data (Obsidian Integration)

---

### 🟨 TICKET-6: Create Obsidian Vault Structure

**Type:** Task  
**Priority:** Medium

**Description:**  
Set up organized folder structure for world data.

**Acceptance Criteria:**

- Folder structure:
    
    /dnd-world/  
      npcs/  
      locations/  
      quests/
    
- At least 2–3 sample `.md` files created

**Definition of Done:**

- Files readable and structured consistently

---

### 🟨 TICKET-7: Implement World Context Loader

**Type:** Task  
**Priority:** High

**Description:**  
Load all markdown files into a single context string.

**Acceptance Criteria:**

- Reads all `.md` files recursively
- Concatenates content into one string
- No crashes on missing files

**Definition of Done:**

- Function returns combined world context

---

### 🟨 TICKET-8: Inject Context into AI Prompt

**Type:** Task  
**Priority:** High

**Description:**  
Include world data in AI prompt generation.

**Acceptance Criteria:**

- Prompt includes:
    - World context
    - Player input
- AI responses reflect world details

**Definition of Done:**

- AI references NPCs/locations correctly

---

## 🧠 EPIC-4: Memory System (Session-Based)

---

### 🟪 TICKET-9: Implement Conversation History

**Type:** Task  
**Priority:** Medium

**Description:**  
Store session dialogue in memory.

**Acceptance Criteria:**

- Player inputs stored
- AI responses stored
- History persists during runtime

**Definition of Done:**

- AI references past interactions

---

### 🟪 TICKET-10: Inject Conversation into Prompt

**Type:** Task  
**Priority:** Medium

**Description:**  
Include conversation history in AI prompts.

**Acceptance Criteria:**

- Prompt includes recent dialogue
- Maintains narrative continuity

**Definition of Done:**

- AI remembers prior actions in session

---

## 🧪 EPIC-5: Testing & Validation

---

### 🟥 TICKET-11: End-to-End Test (Manual Playthrough)

**Type:** Task  
**Priority:** High

**Description:**  
Simulate a short D&D session via API.

**Acceptance Criteria:**

- Player can:
    - Enter location
    - Interact with NPC
    - Continue story
- AI responses are coherent

**Definition of Done:**

- 5–10 interaction loop works without breaking

---

### 🟥 TICKET-12: Basic Error Handling

**Type:** Task  
**Priority:** Medium

**Description:**  
Prevent crashes and improve reliability.

**Acceptance Criteria:**

- Handles:
    - LM Studio not running
    - Empty inputs
    - File read errors
- Returns helpful error messages

**Definition of Done:**

- System fails **gracefully**