# Phase 1 Roadmap

# 🧱 System Blueprint (Phase 1 Only)

[You (Terminal)]  
        ↓  
   FastAPI Server  
        ↓  
   LM Studio (AI)  
        ↑  
   Obsidian (Notes)

---

# 🪜 Step-by-Step Build Plan

## 🟢 Step 1 — Environment Setup

### Install:

- LM Studio
- Python (3.10+)
- Obsidian

### Python packages:

pip install fastapi uvicorn requests python-dotenv

---

## 🟢 Step 2 — Get LM Studio Running

### In LM Studio:

- Download a model (start small, like 7B)
- Start **local server mode** (important)

It will expose something like:

http://localhost:1234/v1/chat/completions

👉 This is your AI brain endpoint.

---

## 🟢 Step 3 — Create Your World Brain (Obsidian)

Create a vault like:

/dnd-world/  
  npcs/  
    eldrin.md  
  locations/  
    riverwood.md  
  quests/  
    missing_caravan.md

### Example file (`eldrin.md`)

Name: Eldrin  
Role: Merchant  
Location: Riverwood  
Personality: Greedy but charming  
Relationship: Friendly to player

💡 Keep it simple and structured. The AI will read this later.

---

## 🟢 Step 4 — Build FastAPI Core

###### Create main.py: 

from fastapi import FastAPI  
import requests  
import os  
  
app = FastAPI()  
  
LM_STUDIO_URL = "http://localhost:1234/v1/chat/completions"  
  
def query_llm(prompt):  
    response = requests.post(  
        LM_STUDIO_URL,  
        json={  
            "model": "local-model",  
            "messages": [  
                {"role": "system", "content": "You are a Dungeon Master narrating a D&D game."},  
                {"role": "user", "content": prompt}  
            ]  
        }  
    )  
    return response.json()["choices"][0]["message"]["content"]  
  
@app.get("/ask")  
def ask(question: str):  
    answer = query_llm(question)  


## 🟢 Step 5 — Run Your Server

uvicorn main:app --reload

Open browser:

http://127.0.0.1:8000/ask?question=I enter the tavern

🎉 You now have a working AI Dungeon Master.

---

## 🟡 Step 6 — Inject World Context (IMPORTANT UPGRADE)

Now we give your AI _memory_.

### Add this function:

def load_world_context():  
    context = ""  
    base_path = "dnd-world"  
  
    for root, dirs, files in os.walk(base_path):  
        for file in files:  
            if file.endswith(".md"):  
                with open(os.path.join(root, file), "r", encoding="utf-8") as f:  
                    context += f.read() + "\n\n"  
  
    return context

---

### Modify your `/ask` route:

@app.get("/ask")  
def ask(question: str):  
    world_context = load_world_context()  
  
    prompt = f"""  
World Context:  
{world_context}  
  
Player Action:  
{question}  
  
Respond as a Dungeon Master continuing the story.  
"""  
  
    answer = query_llm(prompt)  
    return {"response": answer}

---

💡 Now your AI _knows your world_. That’s the turning point.

---

## 🟡 Step 7 — Add Session Memory (Lightweight)

Keep a simple conversation log:

conversation_history = []

Update:

@app.get("/ask")  
def ask(question: str):  
    world_context = load_world_context()  
  
    conversation_history.append(f"Player: {question}")  
  
    prompt = f"""  
World Context:  
{world_context}  
  
Conversation:  
{chr(10).join(conversation_history)}  
  
Continue the story as a Dungeon Master.  
"""  
  
    answer = query_llm(prompt)  
  
    conversation_history.append(f"DM: {answer}")  
  
    return {"response": answer}