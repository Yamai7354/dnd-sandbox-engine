"""World Lorebook — dynamic, keyword-activated + semantically indexed lore entries.

Replaces the retired static Obsidian vault. Each entry is:
- Stored in SQLite (source of truth, editable from mobile UI)
- Triggered deterministically via ``pinned`` or ``keywords``
- Indexed into KGK (``dnd:world:*``) + Qdrant (``dnd_kgk_768``) for semantic recall
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from .game_persistence import _load, _upsert

_LORE_KEY = "world_lorebook"


class LoreEntry(BaseModel):
    id: str = Field(default_factory=lambda: f"LOR-{uuid.uuid4().hex[:6].upper()}")
    title: str
    content: str
    category: Literal["world", "faction", "npc", "location", "rule", "secret", "item"] = "world"
    keywords: list[str] = Field(default_factory=list)
    pinned: bool = False  # Always include in DM context

    def to_snippet(self) -> str:
        return f"[Lore/{self.category}] {self.title}: {self.content.strip()}"


def load_lore_entries(db) -> list[LoreEntry]:
    raw = _load(db, _LORE_KEY, []) or []
    return [LoreEntry.model_validate(item) for item in raw]


def save_lore_entries(db, entries: list[LoreEntry]) -> None:
    _upsert(db, _LORE_KEY, [e.model_dump() for e in entries])


def match_lore_entries(entries: list[LoreEntry], query_text: str) -> list[LoreEntry]:
    """Return pinned entries plus any entry whose title or keywords match ``query_text``."""
    low = (query_text or "").lower()
    matched: list[LoreEntry] = []
    for entry in entries:
        if entry.pinned:
            matched.append(entry)
            continue
        if entry.title.strip().lower() and entry.title.strip().lower() in low:
            matched.append(entry)
            continue
        if any(kw.strip().lower() in low for kw in entry.keywords if kw.strip()):
            matched.append(entry)
    return matched


def parse_lorebook_import(payload: Any) -> list[LoreEntry]:
    """Parse a JSON list, SillyTavern-style ``{entries: ...}``, or Markdown ``## Title`` text."""
    entries: list[LoreEntry] = []

    if isinstance(payload, dict) and isinstance(payload.get("entries"), (dict, list)):
        raw_items = list(payload["entries"].values()) if isinstance(payload["entries"], dict) else payload["entries"]
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or item.get("comment") or "Lore Entry").strip()
            content = str(item.get("content") or "").strip()
            if not content:
                continue
            kws = item.get("keywords") or item.get("key") or []
            if isinstance(kws, str):
                kws = [k.strip() for k in kws.split(",") if k.strip()]
            cat = item.get("category", "world")
            if cat not in ("world", "faction", "npc", "location", "rule", "secret", "item"):
                cat = "world"
            entries.append(
                LoreEntry(
                    title=title,
                    content=content,
                    category=cat,
                    keywords=[str(k).strip() for k in kws if str(k).strip()],
                    pinned=bool(item.get("pinned") or item.get("constant")),
                )
            )
        return entries

    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict) and item.get("content"):
                entries.append(LoreEntry.model_validate(item))
        return entries

    if isinstance(payload, str):
        # Split on markdown H1/H2 headings
        sections = re.split(r"(?m)^#{1,2}\s+", payload.strip())
        for sec in sections:
            sec = sec.strip()
            if not sec:
                continue
            lines = sec.splitlines()
            title = lines[0].strip()
            body = "\n".join(lines[1:]).strip()
            if title and body:
                entries.append(LoreEntry(title=title, content=body, keywords=[title]))
        return entries

    return entries
