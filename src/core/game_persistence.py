"""
Game State Persistence
Saves and loads in-memory engine state (inventory, journal, player gold/location,
character, story arcs) to/from the SQLite CampaignState table.
"""
import json
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from .database import CampaignState
from .mechanics.inventory import InventoryEngine, InventoryItem
from .mechanics.journal import JournalEngine, JournalEntry
from .mechanics.economy import TradingEngine
from .mechanics.navigation import NavigationEngine


def _upsert(db: Session, key: str, value):
    row = db.query(CampaignState).filter_by(key=key).first()
    if row:
        row.value = value
    else:
        row = CampaignState(key=key, value=value)
        db.add(row)
    db.commit()


def _load(db: Session, key: str, default=None):
    row = db.query(CampaignState).filter_by(key=key).first()
    return row.value if row else default


# ---------------------------------------------------------------------------
# Save helpers
# ---------------------------------------------------------------------------

def save_inventory(db: Session, engine: InventoryEngine):
    items = [i.model_dump() for i in engine.items]
    _upsert(db, "inventory_items", items)


def save_player(db: Session, gold: int, location: str):
    _upsert(db, "player_gold", gold)
    _upsert(db, "player_location", location)


def save_character(db: Session, character: Dict[str, Any]):
    _upsert(db, "active_character", character)


def save_story_arcs(db: Session, arcs: List[Dict[str, Any]]):
    _upsert(db, "story_arcs", arcs)


def save_journal(db: Session, engine: JournalEngine):
    entries = [
        {
            "id": e.id, "category": e.category, "title": e.title,
            "content": e.content, "tags": e.tags, "timestamp": e.timestamp,
        }
        for e in engine.entries
    ]
    _upsert(db, "journal_entries", entries)
    _upsert(db, "journal_decisions", engine.decisions)


# ---------------------------------------------------------------------------
# Load helpers — return pre-populated engine instances
# ---------------------------------------------------------------------------

def load_character(db: Session) -> Optional[Dict[str, Any]]:
    character = _load(db, "active_character", None)
    if character:
        # Ensure fields added after initial release are always present
        character.setdefault("status_effects", [])
        character.setdefault("xp", 0)
        character.setdefault("spell_slots_remaining", {})
        character.setdefault("spell_slots_max", {})
        character.setdefault("skill_uses", {})
    return character


def load_story_arcs(db: Session) -> List[Dict[str, Any]]:
    return _load(db, "story_arcs", [])


def load_inventory(db: Session) -> InventoryEngine:
    engine = InventoryEngine()
    raw = _load(db, "inventory_items", [])
    for item_dict in raw:
        try:
            item = InventoryItem(**item_dict)
            engine.items.append(item)
            # Restore equipped slot so the equipped dict survives server restarts
            if item.equipped and item.slot and item.slot in engine.equipped:
                engine.equipped[item.slot] = item
        except Exception:
            pass
    return engine


def load_trading(db: Session) -> TradingEngine:
    engine = TradingEngine()
    engine.player_gold = _load(db, "player_gold", 100)
    return engine


def load_navigation(db: Session, monster_gen=None) -> NavigationEngine:
    engine = NavigationEngine(monster_gen=monster_gen)
    engine.player_location = _load(db, "player_location", "unknown")
    return engine


def save_combat(db: Session, combat_state):
    _upsert(db, "active_combat", combat_state)


def load_combat(db: Session) -> Optional[Dict[str, Any]]:
    return _load(db, "active_combat", None)


# ---------------------------------------------------------------------------
# Campaign Save Slots (CS-1/2/3)
# ---------------------------------------------------------------------------

def save_campaign_slot(db: Session, slot_name: str, bundle: Dict[str, Any]) -> None:
    """CS-3: Save a named campaign slot."""
    _upsert(db, f"campaign_slot_{slot_name}", bundle)
    index: List[Dict[str, Any]] = _load(db, "campaign_slot_index", [])
    index = [s for s in index if s.get("name") != slot_name]
    index.append({
        "name": slot_name,
        "saved_at": bundle.get("saved_at", ""),
        "character_name": bundle.get("character_name", ""),
    })
    _upsert(db, "campaign_slot_index", index)


def load_campaign_slot(db: Session, slot_name: str) -> Optional[Dict[str, Any]]:
    return _load(db, f"campaign_slot_{slot_name}", None)


def list_campaign_slots(db: Session) -> List[Dict[str, Any]]:
    return _load(db, "campaign_slot_index", [])


# ---------------------------------------------------------------------------
# DM Continuity Systems (Session Notes, Foreshadowing Ledger, World Intrusions)
# ---------------------------------------------------------------------------

def save_session_notes(db: Session, notes: str) -> None:
    _upsert(db, "dm_session_notes", notes)

def load_session_notes(db: Session) -> str:
    return _load(db, "dm_session_notes", "")

def save_foreshadowing_ledger(db: Session, ledger: List[Dict[str, Any]]) -> None:
    _upsert(db, "dm_foreshadowing_ledger", ledger)

def load_foreshadowing_ledger(db: Session) -> List[Dict[str, Any]]:
    return _load(db, "dm_foreshadowing_ledger", [])

def save_world_intrusion(db: Session, event: str) -> None:
    _upsert(db, "dm_pending_world_intrusion", event)

def load_world_intrusion(db: Session) -> str:
    return _load(db, "dm_pending_world_intrusion", "")

def load_mechanic_events(db: Session) -> List[Dict[str, Any]]:
    return _load(db, "mechanic_events", [])

def save_mechanic_events(db: Session, events: List[Dict[str, Any]]) -> None:
    _upsert(db, "mechanic_events", events[-50:])

def record_mechanic_event(
    db: Session,
    event_type: str,
    title: str,
    summary: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    event = {
        "id": f"EVT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}",
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "type": event_type,
        "title": title,
        "summary": summary,
        "payload": payload or {},
    }
    events = load_mechanic_events(db)
    events.append(event)
    save_mechanic_events(db, events)
    return event


def load_journal(db: Session) -> JournalEngine:
    engine = JournalEngine()

    raw_entries = _load(db, "journal_entries", [])
    for e in raw_entries:
        entry = JournalEntry(
            category=e.get("category", "event"),
            title=e.get("title", ""),
            content=e.get("content", ""),
            tags=e.get("tags", []),
        )
        entry.id = e.get("id", entry.id)
        entry.timestamp = e.get("timestamp", entry.timestamp)
        engine.entries.append(entry)

    engine.decisions = _load(db, "journal_decisions", [])
    return engine
