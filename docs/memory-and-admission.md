# Three-State Memory, Admission & Compaction

Implementation: `memory/three_state.py`, `memory/hub.py`,
`story_director.py`, and the streaming turn route.

**F3 checkpoint:** canonical turns stage admission and dependent projection jobs before committing; projection no longer depends on a single uninterrupted request succeeding. See [postcommit runtime](postcommit-runtime.md) for retry behavior and [session persistence](session-persistence.md) for snapshot limits.

```mermaid
flowchart TD
    Turn["Completed narrated turn"] --> Chat[("chat_history<br/>all exchanges")]
    Turn --> Job["Persisted admission job when staged"]
    Job --> Gate{"Roll, director/clock update,<br/>consequential intent or local yes?"}
    Gate -->|No| Short["No durable episode<br/>chat still persisted"]
    Gate -->|Yes| E["MemoryEpisode"]
    E --> ProjectionJob["Dependent projection job; stable episode ID"]
    ProjectionJob --> C["CONTENT<br/>world"]
    ProjectionJob --> X["EXPERIENCE<br/>player"]
    ProjectionJob --> P["PERSPECTIVE<br/>player"]
    C & X & P --> KG[("KGK SQLite")]
    C & X & P --> Embed["Embedding client"]
    Embed --> Q[("Qdrant index if available")]
    KG --> Projection["graph.json"]
    KG --> Reflect["Grouped reflection / compaction"]
    Reflect --> Digest[("Director chapter digests")]
    Chat --> Recall["Next turn recall"]
    KG --> Recall
    Q --> Recall
    Digest --> Recall
```

## Episode contract

One stable episode ID groups three typed records:

| Channel | Owner | Stored meaning |
| --- | --- | --- |
| CONTENT | world | Truncated action, roll summary if any, narrated result |
| EXPERIENCE | player ID | Scene tone and constructed experience text |
| PERSPECTIVE | player ID | Constructed interpretation of action and result |

These are template-formatted records, not verified factual extraction or
independently simulated experiences. KGK stores the player-to-event anchor
and event-to-channel relations, with text/metadata on statement properties.
Location is recorded as metadata. Opening scenes use a separate legacy
recording method. Qdrant stores indexed text and episode/record metadata.

`MemoryEpisode.add_perspective_revision()` supports versioning
(`is_current`, `supersedes_id`). KG recent and reflection recall skip
superseded records; automatic revision detection and vector invalidation
are not wired into the turn loop. Semantic search returns indexed snippets
without checking current revision against KGK.

## Admission order

`evaluate_turn_admission()` prioritizes a roll summary, director/clock
update, consequential intent (combat, investigate, persuade, cast, use_item,
travel, rule_change), then optional local yes/no classification for other
beats. Casual chat remains in SQL chat history but is not promoted.
Because quiet turns can trigger director updates, they can also be promoted.

The proposal and persistence are separate steps, not a transaction:
`record_episode()` reports success/failure, but the route does not check that
return before indexing or reporting `memory_promoted`. A promotion flag is
therefore evidence of admission, not confirmation of a durable commit.

## Recall and compaction

The turn route reads last 10 chat messages, up to eight recent KG snippets,
up to eight vector hits and locality context. Pinned lore bypasses the
merged six-candidate rerank limit. On replans, grouped episode reflection
includes recent visited locations and up to eight un-compacted episodes.

Compaction keeps six recent un-compacted episodes out of the older batch;
once at least four eligible older episodes exist, at most ten are summarized
into one digest capped at 600 characters. At most twelve digests remain;
older digests roll into a 1,200-character recap. Raw episodes are not
deleted by compaction. Chat history and compacted-ID lists are not globally
bounded by this process.

KGK uses WAL and synchronous=NORMAL. Qdrant may be unavailable and recall
then falls back to the available sources; this is not independent backup.
Reset removes selected KG entities/relations/statements, but does not
explicitly delete their vector records. Named saves, undo and export do not
restore the complete memory state.
