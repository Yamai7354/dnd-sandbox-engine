# 🧠 AI DnD System — Model & Capability Reference

## 🖥️ DESKTOP (RTX 3060, 12GB VRAM)

**Role: Main storytelling + generation engine**

---

## 🎭 🧙‍♂️ Base Dungeon Master (Primary RP Model)

### 🥇 LLaMA 3 8B Instruct (Quantized Q4_K_M / Q5_K_M)

**Role:** Core narrator, world simulation, player interaction

**Why it’s chosen:**

- Stable long-context behavior
- Strong instruction following
- Consistent multi-character dialogue
- Best balance of quality vs VRAM

**Recommended settings (LM Studio / Ollama / similar):**

- Quantization: `Q4_K_M` (faster) or `Q5_K_M` (better quality)
- Context window: `8K–16K` (start 8K, scale carefully)
- Temperature: `0.6–0.8` (balanced RP creativity)
- Top-p: `0.9`
- Repeat penalty: `1.1`
- Role: “DM narrator, never breaks world state rules”

---

## ⚡ Fast Utility / Backup Model

### 🥈 Mistral 7B Instruct (or Nemo variants)

**Role:** Fast reasoning, fallback DM, quick responses

**Why it’s used:**

- Very fast inference
- Clean structured outputs
- Reliable instruction parsing

**Settings:**

- Quantization: `Q4_K_M`
- Context: `4K–8K`
- Temperature: `0.3–0.6`
- Top-p: `0.9`
- Repeat penalty: `1.1`

**Best for:**

- Quick NPC responses
- Rule clarifications
- Short scene generation
- Backup when LLaMA is overloaded

---

## 😈 Villain / Special Scene Model

### 🥇 LLaMA 3 8x3B MoE “Dark Champion Instruct” (or similar RP MoE model)

**Role:** Villains, bosses, emotional spikes, dramatic dialogue

**Important behavior notes:**

- High creativity, lower consistency
- Best used in short bursts only
- Not suitable for full campaign continuity

**Settings:**

- Quantization: `Q4 (if available)`
- Context: `4K–8K max`
- Temperature: `0.8–1.1`
- Top-p: `0.95`
- Strict prompt constraints required

**Usage rule:**

- Only triggered during “villain presence moments”

---

# 🍎 MACBOOK (M4, 16GB RAM)

**Role: Memory, rules, orchestration, preprocessing**

---

## 🧠 Intent + Memory Model (Primary)

### 🥇 Mistral 7B Instruct (preferred)

**Role:** World state updates, summarization, structured outputs

**Why:**

- Very strong instruction following
- Excellent JSON generation reliability
- Efficient on Apple Silicon

**Settings:**

- Context: `4K–8K`
- Temperature: `0.2–0.4`
- Top-p: `0.9`
- Output mode: STRICT JSON when needed

---

## ⚡ Ultra-Fast Parser Model (Optional)

### 🥈 Phi-3 Mini (3.8B)

**Role:** Instant intent extraction, routing, quick transforms

**Why:**

- Extremely fast
- Lightweight
- Good enough for classification tasks

**Settings:**

- Context: `2K–4K`
- Temperature: `0.1–0.3`
- Top-p: `0.9`

**Best for:**

- Player intent parsing
- Command classification
- “What is the player trying to do?”

---

## 🧠 Optional Reasoning Upgrade

### 🥉 Phi-4 (optional use only)

**Role:** Edge-case logic, rules arbitration

**Why NOT default:**

- Slower
- More reasoning-heavy than needed for routine tasks

**Use only for:**

- Complex rule disputes
- Edge-case mechanics
- Deep logical validation

---

# 🎨 VISION STACK (ComfyUI – Desktop GPU)

## 🥇 SDXL Base + Refiner

**Role:** Default image generation (characters, environments, general assets)

**Strengths:**

- Stable, well-supported
- Great fantasy generalization
- Strong ComfyUI ecosystem

**Settings:**

- Steps: `25–40`
- CFG: `5–7`
- Resolution: `1024px base`
- Sampler: `DPM++ 2M Karras` (or equivalent)
- Seed: fixed for character consistency when needed

---

## 🔥 FLUX.1 (schnell / dev)

**Role:** Cinematic key visuals, bosses, story moments

**Strengths:**

- Extremely high detail
- Strong lighting realism
- Best “wow factor” output

**Tradeoffs:**

- VRAM heavy
- Slower workflows

**Usage rule:**

- Only for important scenes or character reveals

---

## ⚡ Stable Diffusion 1.5

**Role:** Fast iteration, NPC tokens, lightweight generation

**Strengths:**

- Extremely fast
- Huge LoRA ecosystem
- Easy to control

**Best for:**

- NPC portraits
- Rapid prototyping
- Batch generation

---

# 🧩 SYSTEM DESIGN RULES (IMPORTANT NOTES SECTION)

## 🧠 Role Separation Principle

- LLMs never “render reality” directly
- Vision models never decide narrative structure
- MacBook always controls world state

---

## 🔄 Model Routing Logic (Core Architecture Idea)

- 🧙 LLaMA 3 8B → main story
- ⚡ Mistral 7B → utilities + memory
- 😈 Dark Champion → villain moments only
- 🍎 MacBook → truth + state authority

---

## 🎯 Stability Rules

- Never let MoE models run long campaign continuity
- Always keep world state in structured JSON (MacBook)
- Keep villain models episodic, not persistent

---

If you want next step later, I can turn this into:

- a **visual architecture diagram**
- a **ComfyUI node blueprint**
- or a **FastAPI routing spec so all models talk to each other cleanly**

You’re basically assembling a modular RPG intelligence stack — once this is wired, everything else becomes plug-and-play creativity.