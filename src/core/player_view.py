"""Player-visible state projection, discovery provenance, and privacy filtering.

Implements P1 Playable Game Surface contracts:
- DND-008: typed, revisioned player view with strict omission of private DM secrets,
  hidden clocks, motives, and undiscovered entities.
- DND-010: discovered-location graph and reachable route validation.
- DND-012: event-linked journal entries (idempotent) and observable relationship views.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from .campaign_state import DynamicClock
from .session_store import scoped_get, scoped_set


# ── Discovery State & Provenance ─────────────────────────────────────────────

class DiscoveryRecord(BaseModel):
    kind: Literal["location", "route", "npc", "faction", "quest", "fact"]
    key: str
    label: str = ""
    source: str = "event"
    event_id: str = ""
    turn_id: str = ""
    ts: int = Field(default_factory=lambda: int(time.time()))


class DiscoveryState(BaseModel):
    locations: list[str] = Field(default_factory=list)
    routes: list[str] = Field(default_factory=list)  # canonical "loc_a->loc_b" (sorted undirected or directed)
    npcs: list[str] = Field(default_factory=list)
    factions: list[str] = Field(default_factory=list)
    quests: list[str] = Field(default_factory=list)
    facts: list[DiscoveryRecord] = Field(default_factory=list)
    log: list[DiscoveryRecord] = Field(default_factory=list)


def _norm(raw: str) -> str:
    return (raw or "").strip().lower()


def route_key(a: str, b: str) -> str:
    left, right = sorted((_norm(a), _norm(b)))
    return f"{left}->{right}"


def load_discovery(db, campaign_id: str, world_id: str) -> DiscoveryState:
    raw = scoped_get(db, campaign_id, world_id, "discovery_state", None)
    if isinstance(raw, dict):
        try:
            return DiscoveryState.model_validate(raw)
        except Exception:
            pass
    return DiscoveryState()


def save_discovery(db, campaign_id: str, world_id: str, state: DiscoveryState, *, commit: bool = True) -> None:
    scoped_set(db, campaign_id, world_id, "discovery_state", state.model_dump(), commit=commit)


def record_discovery(
    state: DiscoveryState,
    *,
    kind: Literal["location", "route", "npc", "faction", "quest", "fact"],
    key: str,
    label: str = "",
    source: str = "event",
    event_id: str = "",
    turn_id: str = "",
) -> bool:
    """Idempotently mark an entity/route/fact as discovered. Returns True if newly added."""
    clean_key = key.strip()
    if not clean_key:
        return False
    norm_key = _norm(clean_key)
    added = False

    if kind == "location":
        if norm_key not in {_norm(x) for x in state.locations}:
            state.locations.append(clean_key)
            added = True
    elif kind == "route":
        parts = [p.strip() for p in clean_key.split("->", 1)]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            return False
        rk = route_key(parts[0], parts[1])
        if rk not in set(state.routes):
            state.routes.append(rk)
            added = True
        norm_key = rk
    elif kind == "npc":
        if norm_key not in {_norm(x) for x in state.npcs}:
            state.npcs.append(clean_key)
            added = True
    elif kind == "faction":
        if norm_key not in {_norm(x) for x in state.factions}:
            state.factions.append(clean_key)
            added = True
    elif kind == "quest":
        if norm_key not in {_norm(x) for x in state.quests}:
            state.quests.append(clean_key)
            added = True
    elif kind == "fact":
        if norm_key not in {_norm(f.key) for f in state.facts}:
            rec = DiscoveryRecord(
                kind="fact",
                key=clean_key,
                label=label or clean_key,
                source=source,
                event_id=event_id,
                turn_id=turn_id,
            )
            state.facts.append(rec)
            added = True

    if added:
        state.log.append(
            DiscoveryRecord(
                kind=kind,
                key=norm_key if kind == "route" else clean_key,
                label=label or clean_key,
                source=source,
                event_id=event_id,
                turn_id=turn_id,
            )
        )
        state.log = state.log[-200:]
    return added


# ── Player-Visible Journal (DND-012) ─────────────────────────────────────────

class PlayerJournalEntry(BaseModel):
    entry_id: str = Field(default_factory=lambda: f"JRN-{uuid.uuid4().hex[:8].upper()}")
    event_id: str = ""
    category: Literal["quest", "discovery", "travel", "relationship", "consequence", "note"] = "note"
    title: str
    detail: str = ""
    ts: int = Field(default_factory=lambda: int(time.time()))


def load_player_journal(db, campaign_id: str, world_id: str) -> list[PlayerJournalEntry]:
    raw = scoped_get(db, campaign_id, world_id, "player_journal", []) or []
    out: list[PlayerJournalEntry] = []
    for item in raw:
        try:
            out.append(PlayerJournalEntry.model_validate(item))
        except Exception:
            continue
    return out


def save_player_journal(
    db,
    campaign_id: str,
    world_id: str,
    entries: list[PlayerJournalEntry],
    *,
    commit: bool = True,
) -> None:
    scoped_set(db, campaign_id, world_id, "player_journal", [e.model_dump() for e in entries[-200:]], commit=commit)


def append_journal_entry(
    db,
    campaign_id: str,
    world_id: str,
    entry: PlayerJournalEntry,
    *,
    commit: bool = True,
) -> bool:
    """Append a journal entry idempotently (deduped by entry_id or non-empty event_id)."""
    entries = load_player_journal(db, campaign_id, world_id)
    for existing in entries:
        if existing.entry_id == entry.entry_id:
            return False
        if entry.event_id and existing.event_id == entry.event_id:
            return False
    entries.append(entry)
    save_player_journal(db, campaign_id, world_id, entries, commit=commit)
    return True


# ── Player-Safe View Models (zero secrets / hidden fields) ───────────────────

class PlayerLocationView(BaseModel):
    name: str
    kind: str = "settlement"
    description: str = ""
    connected_to: list[str] = Field(default_factory=list)
    is_current: bool = False


class PlayerNPCView(BaseModel):
    name: str
    role: str = ""
    location: str = ""
    faction: str = ""


class PlayerFactionView(BaseModel):
    name: str
    standing: int = 0
    attitude: str = "neutral"


class PlayerQuestView(BaseModel):
    title: str
    kind: Literal["story", "side", "faction"] = "story"
    summary: str = ""
    status: str = "active"


class PlayerClockView(BaseModel):
    id: str
    label: str
    segments: int
    filled: int
    kind: str
    completed: bool


class PlayerStateView(BaseModel):
    campaign_id: str
    world_id: str
    revision: int
    current_location: str
    vitals: dict[str, Any]
    character: dict[str, Any] | None = None
    inventory: dict[str, Any]
    discovered_locations: list[PlayerLocationView] = Field(default_factory=list)
    known_routes: list[dict[str, str]] = Field(default_factory=list)
    visible_npcs: list[PlayerNPCView] = Field(default_factory=list)
    visible_factions: list[PlayerFactionView] = Field(default_factory=list)
    visible_quests: list[PlayerQuestView] = Field(default_factory=list)
    visible_clocks: list[PlayerClockView] = Field(default_factory=list)
    discovered_facts: list[DiscoveryRecord] = Field(default_factory=list)
    journal_entries: list[PlayerJournalEntry] = Field(default_factory=list)
    recent_consequences: list[dict[str, Any]] = Field(default_factory=list)


def _standing_to_attitude(standing: int) -> str:
    if standing >= 5:
        return "allied"
    if standing >= 2:
        return "friendly"
    if standing <= -5:
        return "hostile"
    if standing <= -2:
        return "wary"
    return "neutral"


def build_player_state_view(
    *,
    campaign_id: str,
    world_id: str,
    revision: int,
    current_location: str,
    character: dict[str, Any] | None,
    inventory: dict[str, Any],
    gold: int,
    clocks: list[DynamicClock],
    director_notes: Any | None,
    discovery: DiscoveryState,
    journal_entries: list[PlayerJournalEntry],
    mechanic_events: list[dict[str, Any]],
) -> PlayerStateView:
    """Build a strictly filtered player-facing state projection.

    Never exposes: ``secret``, ``motive``, ``threat_if_ignored``, ``hook`` (for
    undiscovered quests), ``secret_twists``, ``next_beats``, ``foreshadowing``,
    hidden clocks, or undiscovered world locations/NPCs/quests/factions.
    """
    char_dict = dict(character) if isinstance(character, dict) else {}
    max_hp = int(char_dict.get("max_hp") or 20)
    hp = int(char_dict["hp"]) if char_dict.get("hp") is not None else max_hp
    vitals = {
        "hp": hp,
        "max_hp": max_hp,
        "dead": bool(char_dict.get("dead", False)),
        "gold": int(gold),
    }

    disc_locs = {_norm(x) for x in discovery.locations}
    if current_location:
        disc_locs.add(_norm(current_location))
    disc_routes = set(discovery.routes)
    disc_npcs = {_norm(x) for x in discovery.npcs}
    disc_factions = {_norm(x) for x in discovery.factions}
    disc_quests = {_norm(x) for x in discovery.quests}

    loc_views: list[PlayerLocationView] = []
    seen_loc_names: set[str] = set()
    known_route_pairs: list[dict[str, str]] = []
    seen_route_keys: set[str] = set()

    if director_notes is not None:
        for loc in getattr(director_notes, "locations", []) or []:
            ln = _norm(loc.name)
            if ln not in disc_locs:
                continue
            seen_loc_names.add(ln)
            # Only expose connections that are themselves discovered OR explicitly marked as known routes
            visible_conns: list[str] = []
            for conn in getattr(loc, "connected_to", []) or []:
                rk = route_key(loc.name, conn)
                if _norm(conn) in disc_locs or rk in disc_routes:
                    visible_conns.append(conn)
                    if rk not in seen_route_keys:
                        seen_route_keys.add(rk)
                        known_route_pairs.append({"from": loc.name, "to": conn})
            loc_views.append(
                PlayerLocationView(
                    name=loc.name,
                    kind=loc.kind,
                    description=loc.description,
                    connected_to=visible_conns,
                    is_current=(ln == _norm(current_location)),
                )
            )

    # Always include current_location even if not in director_notes
    if current_location and _norm(current_location) not in seen_loc_names:
        loc_views.insert(
            0,
            PlayerLocationView(
                name=current_location,
                kind="area",
                description="",
                connected_to=[],
                is_current=True,
            ),
        )
    # Include any explicitly discovered routes not already present
    for rk in sorted(disc_routes):
        if rk in seen_route_keys:
            continue
        parts = rk.split("->", 1)
        if len(parts) == 2:
            seen_route_keys.add(rk)
            known_route_pairs.append({"from": parts[0].title(), "to": parts[1].title()})

    npc_views: list[PlayerNPCView] = []
    faction_views: list[PlayerFactionView] = []
    quest_views: list[PlayerQuestView] = []

    if director_notes is not None:
        for npc in getattr(director_notes, "npcs", []) or []:
            if _norm(npc.name) in disc_npcs:
                npc_views.append(
                    PlayerNPCView(
                        name=npc.name,
                        role=npc.role,
                        location=npc.location,
                        faction=npc.faction,
                    )
                )
        for fac in getattr(director_notes, "factions", []) or []:
            if _norm(fac.name) in disc_factions:
                faction_views.append(
                    PlayerFactionView(
                        name=fac.name,
                        standing=fac.standing,
                        attitude=_standing_to_attitude(fac.standing),
                    )
                )
        for q in getattr(director_notes, "quests", []) or []:
            if _norm(q.title) in disc_quests:
                quest_views.append(
                    PlayerQuestView(
                        title=q.title,
                        kind=q.kind,
                        summary=q.summary,
                        status=q.status,
                    )
                )

    visible_clocks = [
        PlayerClockView(
            id=c.id,
            label=c.label,
            segments=c.segments,
            filled=c.filled,
            kind=c.kind,
            completed=c.completed,
        )
        for c in clocks
        if not c.hidden
    ]

    # Public consequence feed: observable change title/detail without raw private payload
    consequences: list[dict[str, Any]] = []
    for ev in mechanic_events[-12:]:
        kind = str(ev.get("kind") or "")
        if kind in ("clock_triggered", "faction_standing", "damage", "travel", "rule_change", "discovery"):
            consequences.append({
                "id": ev.get("id", ""),
                "kind": kind,
                "title": ev.get("title", ""),
                "detail": ev.get("detail", ""),
                "ts": ev.get("ts", 0),
            })

    return PlayerStateView(
        campaign_id=campaign_id,
        world_id=world_id,
        revision=revision,
        current_location=current_location,
        vitals=vitals,
        character=character,
        inventory=inventory,
        discovered_locations=loc_views,
        known_routes=known_route_pairs,
        visible_npcs=npc_views,
        visible_factions=faction_views,
        visible_quests=quest_views,
        visible_clocks=visible_clocks,
        discovered_facts=list(discovery.facts),
        journal_entries=list(journal_entries),
        recent_consequences=list(reversed(consequences)),
    )


def get_reachable_destinations(
    current_location: str,
    discovery: DiscoveryState,
    director_notes: Any | None,
) -> list[str]:
    """Return destination names reachable from ``current_location`` via known routes only."""
    cur_norm = _norm(current_location)
    reachable: dict[str, str] = {}

    for rk in discovery.routes:
        parts = rk.split("->", 1)
        if len(parts) != 2:
            continue
        a, b = parts[0], parts[1]
        if a == cur_norm and b != cur_norm:
            reachable[b] = b.title()
        elif b == cur_norm and a != cur_norm:
            reachable[a] = a.title()

    if director_notes is not None:
        disc_locs = {_norm(x) for x in discovery.locations}
        disc_locs.add(cur_norm)
        for loc in getattr(director_notes, "locations", []) or []:
            ln = _norm(loc.name)
            if ln == cur_norm:
                for conn in getattr(loc, "connected_to", []) or []:
                    cn = _norm(conn)
                    if cn in disc_locs or route_key(loc.name, conn) in set(discovery.routes):
                        reachable[cn] = conn
            elif ln in reachable:
                # Preserve exact casing from director_notes
                reachable[ln] = loc.name

    return sorted(reachable.values())
