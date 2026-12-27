"""Unified campaign state helpers: dynamic clocks, append-only Undo snapshots, and live DM state view."""

from __future__ import annotations

import copy
import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from .game_persistence import _load as load_state, _upsert as save_state


class DynamicClock(BaseModel):
    """Progress clock (4/6/8 segments) so delays and choices create real consequences.

    Lifecycle (DND-016):
    - ``active``: segments still filling
    - ``triggered``: just filled; eligible to resolve its consequence exactly once
    - ``resolved``: consequence already applied and logged; never re-fires
    """

    id: str = Field(default_factory=lambda: f"CLK-{uuid.uuid4().hex[:6].upper()}")
    label: str
    segments: int = Field(default=6, ge=2, le=12)
    filled: int = Field(default=0, ge=0)
    kind: Literal["threat", "faction", "quest", "mystery"] = "threat"
    consequence: str = ""
    hidden: bool = False
    completed: bool = False
    status: Literal["active", "triggered", "resolved"] = "active"
    resolved_at_time: int | None = None
    resolved_event_id: str | None = None

    def tick(self, amount: int = 1) -> bool:
        """Advance the clock; returns True ONLY on the transition into ``triggered``."""
        if self.status == "resolved":
            return False
        was_done = self.completed or self.status == "triggered"
        self.filled = max(0, min(self.segments, self.filled + amount))
        if self.filled >= self.segments:
            self.completed = True
            if not was_done:
                self.status = "triggered"
                return True
        return False

    def mark_resolved(self, *, world_time: int = 0, event_id: str = "") -> bool:
        """Transition a completed/triggered clock to ``resolved`` exactly once."""
        if self.status == "resolved":
            return False
        self.completed = True
        self.status = "resolved"
        self.resolved_at_time = world_time
        self.resolved_event_id = event_id or self.resolved_event_id
        return True


_CLOCKS_KEY = "dynamic_clocks"
_UNDO_KEY = "turn_undo_log"
_MAX_UNDO = 20


def load_clocks(db) -> list[DynamicClock]:
    raw = load_state(db, _CLOCKS_KEY, []) or []
    return [DynamicClock.model_validate(item) for item in raw]


def save_clocks(db, clocks: list[DynamicClock]) -> None:
    save_state(db, _CLOCKS_KEY, [c.model_dump() for c in clocks])


def push_undo_snapshot(db, label: str, snapshot: dict[str, Any]) -> None:
    """Append a state-before snapshot so Undo restores cleanly without losing history."""
    log = list(load_state(db, _UNDO_KEY, []) or [])
    log.append(
        {
            "id": uuid.uuid4().hex[:8],
            "ts": int(time.time()),
            "label": label,
            "state": copy.deepcopy(snapshot),
        }
    )
    if len(log) > _MAX_UNDO:
        log = log[-_MAX_UNDO:]
    save_state(db, _UNDO_KEY, log)


def pop_undo_snapshot(db) -> dict[str, Any] | None:
    """Pop and return the most recent undo snapshot, or ``None`` if empty."""
    log = list(load_state(db, _UNDO_KEY, []) or [])
    if not log:
        return None
    entry = log.pop()
    save_state(db, _UNDO_KEY, log)
    return entry


def build_unified_snapshot(
    *,
    character: dict[str, Any] | None = None,
    inventory: dict[str, Any] | None = None,
    location: str | None = None,
    quests: list[dict[str, Any]] | None = None,
    factions: list[dict[str, Any]] | None = None,
    clocks: list[DynamicClock] | None = None,
    mechanic_events: list[dict[str, Any]] | None = None,
    player_id: str = "player_1",
) -> str:
    """Build a compact, authoritative snapshot tying sidebar state directly into the DM prompt."""
    sections: list[str] = [f"Active Player ID: {player_id}"]

    if character:
        name = character.get("name", "Unnamed")
        race = character.get("race", "")
        cls = character.get("character_class") or character.get("class", "")
        lvl = character.get("level", 1)
        hp = character.get("hp", "?")
        max_hp = character.get("max_hp", "?")
        ac = character.get("ac", "?")
        line = f"Character: {name} — Lv {lvl} {race} {cls} (HP {hp}/{max_hp}, AC {ac})"
        sections.append(line.strip())
        perk = character.get("signature_perk")
        if isinstance(perk, dict) and perk.get("name"):
            sections.append(f"Signature Perk: {perk['name']} — {perk.get('description', '')}")

    if location:
        sections.append(f"Current Location: {location}")

    if inventory:
        equipped = inventory.get("equipped") or {}
        if isinstance(equipped, dict) and equipped:
            eq_str = ", ".join(f"{slot}: {item}" for slot, item in equipped.items() if item)
            if eq_str:
                sections.append(f"Equipped: {eq_str}")
        gold = inventory.get("gold")
        if gold is not None:
            sections.append(f"Gold: {gold}")

    if quests:
        q_lines = [f"- {q.get('title') or q.get('name', 'Quest')} ({q.get('status', 'active')})" for q in quests[:6]]
        sections.append("Active Quests:\n" + "\n".join(q_lines))

    if factions:
        f_lines = [f"- {f.get('name', 'Faction')}: standing {f.get('standing', 0)}" for f in factions[:6]]
        sections.append("Faction Standings:\n" + "\n".join(f_lines))

    if clocks:
        c_lines = []
        for c in clocks:
            if c.completed:
                c_lines.append(f"- [TRIGGERED] {c.label} ({c.filled}/{c.segments}): {c.consequence}")
            else:
                tag = "[HIDDEN] " if c.hidden else ""
                c_lines.append(f"- {tag}{c.label} ({c.filled}/{c.segments}, {c.kind})")
        sections.append("Active Clocks (consequences of delay/failure):\n" + "\n".join(c_lines))

    if mechanic_events:
        m_lines = [f"- {e.get('title', 'Event')}: {e.get('summary', '')}" for e in mechanic_events[-8:]]
        sections.append("Recent Mechanics (rolls/loot/rests/edits — ACKNOWLEDGE these):\n" + "\n".join(m_lines))

    return "\n".join(sections)
