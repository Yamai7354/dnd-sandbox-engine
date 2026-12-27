# System Architecture (v2)

As implemented at `c5170c1`. Solid edges below are wired paths; dashed
edges are optional or configuration-dependent. One app process hosts one
active runtime state and one configured campaign/world scope.

## System map

```mermaid
flowchart TB
    P["Player"]
    UI["React / Vite<br/>Play, Rules, Dice"]
    API["FastAPI :8001<br/>app.py + v2_routes.py"]
    TURN["DMPipelineV2<br/>decision, recall, narration"]
    CTX["MAR ContextPipeline<br/>five ordered fragments"]
    GEN["World generator /<br/>character creator"]
    DIRECTOR["Story Director<br/>plans, clocks, factions"]
    RULES["RuleSet / roll_check<br/>HP and mechanics"]
    HUB["CampaignMemoryHub<br/>scoped KGK access"]
    DB[("dnd_state.db<br/>runtime SQLite")]
    KG[("kgk.db<br/>durable graph")]
    NX["graph.json<br/>NetworkX projection"]
    VIEW["PyVis debug viewer"]
    DEC["Decision :8090"]
    EMB["Embedding :8801"]
    RRK["Reranker :8804"]
    QDR[("Qdrant :6335<br/>dnd_kgk_768")]
    VOICE["Story / voice model"]
    HELP["Helper / logic model"]
    SPEECH["ElevenLabs STT / TTS"]
    P --> UI -->|"HTTP + SSE"| API
    API --> TURN & GEN & DIRECTOR & RULES
    API --> DB & HUB & VIEW
    TURN --> CTX & DEC & EMB & RRK
    CTX --> VOICE
    TURN --> HELP
    GEN --> HELP
    DIRECTOR --> HELP
    HUB --> KG --> NX --> VIEW
    HUB -.-> QDR
    API -.-> SPEECH
```

## Turn sequence

```mermaid
sequenceDiagram
    participant U as Play UI
    participant A as v2 turn route
    participant D as Local Decision
    participant S as Runtime SQLite
    participant M as KGK / recall
    participant R as MAR / ModelRouter
    U->>A: POST /dm/turn/stream
    A->>D: 8 parallel gates
    A->>S: Load rules and vitals
    alt Manual check required
        A-->>U: roll_required SSE; stop
        U->>A: POST /roll
        A-->>U: RollOutcome
        U->>A: Resubmit action + roll_result
    end
    A->>A: Resolve roll and damage if applicable
    A->>S: Persist damage / mechanic events
    A->>M: Semantic + recent + local world recall
    A->>A: Merge pinned lore and reranked candidates
    A->>R: Assemble context + narration prompt
    A-->>U: meta (roll, HP, death)
    loop Streaming narration
        R-->>A: token
        A-->>U: token
    end
    A->>S: Save user and assistant messages
    A->>D: Clock, location, reaction, stalling
    A->>S: Save changed clocks, location, standing
    opt Director replan triggered
        A->>M: Recall previous promoted episodes
        A->>R: Compact / update plot notes
        A->>S: Save DirectorNotes
    end
    A->>M: Admission proposal; persist/index if selected
    A->>R: Suggest up to four actions
    A-->>U: done (state, suggestions, memory status)
```

The route's eight initial gates are **intent, needs_roll, difficulty,
scene_mood, rules_fit, story_shifted, advantage, reply_mode**. Additional
local decisions select NPC voice, earned interruptions, failed-check damage,
clock ticks, location, faction reaction, stalling and ambiguous memory
admission. These are classifications, not independent autonomous agents.

Risk uses the active RuleSet. Diceless suppresses rolls; otherwise a manual
request or `rules_fit && needs_roll` enters the roll path. The client can
pause for a check or enable auto-roll. The resumed request currently accepts
a client-supplied `RollOutcome`, not a verified server-issued roll ID.

Recall embeds the action, searches Qdrant when available, merges non-pinned
lore, supplied snippets, recent KG episodes and tactical catalog hints, then
reranks to six; pinned lore is retained separately. A second locality-first
read adds connected locations, NPCs, relevant factions and quests to private
Director context. The MAR context order is:

| Priority | Provider |
| --- | --- |
| 10 | campaign_state |
| 15 | director_notes |
| 20 | recalled_memory |
| 30 | recent_history (last 10 messages) |
| 40 | player_turn |

Default streamed narration cap: `DND_STORY_MAX_TOKENS=260`. After narration,
the Director may replan on quiet, stalling, shifted, travel/combat or periodic
turns. Its returned clock suggestions are currently ignored by the route;
actual automatic ticking comes from local Decision. See [Director](story-director.md).

## State ownership and persistence

```mermaid
flowchart LR
    API["Turn / world / save routes"]
    SQL[("Runtime DB<br/>campaign_state + chat_history")]
    KG[("KGK DB<br/>world + campaign + catalog")]
    Q[("Qdrant<br/>semantic index")]
    G["graph.json<br/>derived projection"]
    U["Player UI<br/>session + SSE"]
    V["Debug graph viewer"]
    API -->|"keys, chat, vitals, clocks, notes"| SQL
    API -->|"seed world / admitted episodes"| KG
    API -->|"channel vectors"| Q
    KG --> G --> V
    SQL --> API --> U
    Q -->|"matching snippets"| API
    KG -->|"local entities / recent episodes"| API
```

| Store | Current location and responsibility |
| --- | --- |
| Runtime SQLAlchemy SQLite | `E:/ai/dnd/dnd_state.db` hardcoded in `database.init_db()`; active character, location, rules, notes, clocks, lore, inventory, save metadata and chat |
| KGK SQLite (WAL) | `DND_DATA_DIR/campaigns/<campaign>/kgk.db`; world contracts and durable episodes |
| NetworkX | Same campaign directory, `graph.json`; derived projection for debugging, not authoritative gameplay state |
| Qdrant | Optional shared service; namespace-filtered indexed snippets in `dnd_kgk_768` by default |
| Browser localStorage | Genre, onboarding, player ID, auto-roll preference; not authoritative campaign state |

`runtime_db_path` is declared by the hub but not wired to runtime SQLAlchemy.
`DND_DATA_DIR` defaults to relative `data`; because start.bat launches from
`src`, use an absolute configured path to avoid split data roots. Named saves
and undo do not snapshot KGK/Qdrant; see [readiness](sandbox-readiness.md).

## Runtime services

| Service | Default / configuration |
| --- | --- |
| Game app | :8001 (configured by DND_APP_PORT) |
| Decision | :8090, DECISION_URL / DECISION_MODEL |
| Embeddings | :8801/v1, EMBED_URL / EMBED_MODEL; default index 768 dimensions |
| Reranker | :8804/v1, RERANK_URL / RERANK_MODEL |
| Qdrant | :6335 via start.bat; DND_QDRANT_COLLECTION |
| ModelRouter | Cloud story/helper via VOICE_URL/MODEL and HELPER_URL/MODEL; legacy local profiles remain |
| ElevenLabs | Optional; SPEECH_ENABLED defaults false |
| Sibling MAR / KGK | Editable local dependencies; do not modify sibling repos |

No live services were probed for this documentation. The app does not require
Neo4j, MGL or Obsidian in its mounted v2 turn path. The startup script can
optionally expose the server via Cloudflare; invite checks apply to selected
routes, not uniform access control. Keep debug graph and private notes away
from public players until a player-safe view exists.
