# Three-State Memory, Admission & Compaction

Implementations:
- [`src/core/memory/three_state.py`](../src/core/memory/three_state.py)
- [`src/core/memory/hub.py`](../src/core/memory/hub.py)
- [`src/core/story_director.py`](../src/core/story_director.py)

## 1. Three-State Episode Contracts

Each promoted campaign episode shares one stable `episode_id` and stores three
distinct typed channels (`MemoryChannel`):

| Channel | Owner | Purpose |
| :--- | :--- | :--- |
| `CONTENT` | `world` | Observable actions, rolls, outcomes, and state changes (no invented feelings). |
| `EXPERIENCE` | `player_id` | Lived quality: scene mood, tension, and immediate reaction. |
| `PERSPECTIVE` | `player_id` | Interpreted meaning. Versioned with `is_current` and `supersedes_id`. |

When a later twist reframes an event, `MemoryEpisode.add_perspective_revision()`
marks the earlier interpretation `is_current=False` (preserved as history) and
attaches the new one as `is_current=True` with `supersedes_id` pointing back.
`recall_recent()` and `recall_episodes_for_reflection()` skip superseded
perspectives so "believed then" never leaks as "believes now."

Qdrant payloads (`to_embedding_payload()`) act strictly as a **semantic index**
back to durable `episode_id` / `record_id` values — never as the source of truth.

## 2. Staged Memory Admission (`propose → commit`)

Casual tavern banter stays in disposable `recent_history` instead of cluttering
the knowledge graph or vector store. `evaluate_turn_admission()` promotes a turn
only when one of these holds:

1. A server-side dice roll occurred (`dice_outcome`).
2. The Story Director updated/ticked clocks (`director_beat`).
3. Intent is consequential (`combat`, `investigate`, `persuade`, `cast`,
   `use_item`, `travel`, `rule_change`).
4. The local Decision gate (`:8090`) answers `yes` for ambiguous roleplay
   (promises, secrets, discoveries, relationship shifts).

## 3. SQLite WAL Mode

`CampaignMemoryHub._build_persistent_kernel()` enables:
```sql
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
```
on the shared `kgk.db` connection so bulk seeding and turn writes stay fast
without blocking concurrent reads.

## 4. Non-Destructive Episode Compaction

Long campaigns accumulate hundreds of turns. `compact_old_episodes()` keeps
active context sharp without deleting history:

- Raw three-state episodes stay permanently in `kgk.db`.
- The newest **6** episodes remain in full detail for reflection.
- Once **4+** uncompacted older episodes exist (batches up to 10), `HELPER_MODEL`
  writes a single 2–4 sentence chapter digest appended to
  `DirectorNotes.chapter_summaries`, and records their IDs in
  `DirectorNotes.compacted_episode_ids` so nothing is double-compacted.
- If `chapter_summaries` exceeds **12**, the oldest chapter rolls into
  `DirectorNotes.campaign_arc_recap` (capped at 1,200 chars), keeping prompt
  size strictly bounded even on a 500-turn campaign.
