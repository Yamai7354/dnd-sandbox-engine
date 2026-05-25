"""
GP-B40: Player Journal
GP-B41: Choice Tracking System
"""
from typing import Dict, Any, List, Optional
from datetime import datetime


class JournalEntry:
    def __init__(self, category: str, title: str, content: str, tags: List[str] = None):
        self.id = f"JRN-{datetime.now().strftime('%Y%m%d%H%M%S%f')[:18]}"
        self.category = category  # quest, decision, discovery, event
        self.title = title
        self.content = content
        self.tags = tags or []
        self.timestamp = datetime.now().isoformat()


class JournalEngine:
    """
    Tracks quests, decisions, discoveries, and major events.
    Accessible by the DM agent for context-aware storytelling.
    """

    def __init__(self):
        self.entries: List[JournalEntry] = []
        self.decisions: List[Dict[str, Any]] = []  # GP-B41

    # --- GP-B40: Player Journal ---

    def add_entry(self, category: str, title: str, content: str,
                  tags: List[str] = None) -> Dict[str, Any]:
        """Record a new journal entry."""
        entry = JournalEntry(category, title, content, tags)
        self.entries.append(entry)
        return {
            "id": entry.id,
            "category": category,
            "title": title,
            "timestamp": entry.timestamp,
        }

    def get_entries(self, category: Optional[str] = None,
                    limit: int = 20) -> List[Dict[str, Any]]:
        """Retrieve journal entries, optionally filtered by category."""
        filtered = self.entries
        if category:
            filtered = [e for e in filtered if e.category == category]

        # Most recent first
        filtered = sorted(filtered, key=lambda e: e.timestamp, reverse=True)[:limit]
        return [
            {
                "id": e.id,
                "category": e.category,
                "title": e.title,
                "content": e.content,
                "tags": e.tags,
                "timestamp": e.timestamp,
            }
            for e in filtered
        ]

    # --- GP-B41: Choice Tracking System ---

    def record_decision(self, situation: str, choice_made: str,
                        alternatives: List[str] = None,
                        consequences: Optional[str] = None) -> Dict[str, Any]:
        """
        Record a major player decision. These are surfaced to the DM agent
        so it can reference past choices for narrative continuity.
        """
        decision = {
            "id": f"DEC-{len(self.decisions) + 1:04d}",
            "situation": situation,
            "choice_made": choice_made,
            "alternatives": alternatives or [],
            "consequences": consequences,
            "timestamp": datetime.now().isoformat(),
        }
        self.decisions.append(decision)

        # Also log as a journal entry
        self.add_entry(
            category="decision",
            title=f"Decision: {situation[:50]}",
            content=f"Chose: {choice_made}. Alternatives: {', '.join(alternatives or ['none'])}",
            tags=["major_choice"],
        )

        return decision

    def get_decisions(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Retrieve recent decisions for DM context injection."""
        return sorted(self.decisions, key=lambda d: d["timestamp"], reverse=True)[:limit]

    def get_dm_context_summary(self) -> str:
        """
        Generate a condensed summary of recent journal + decisions
        for injection into the DM engine's context window.
        """
        recent_entries = self.get_entries(limit=5)
        recent_decisions = self.get_decisions(limit=3)

        parts = ["=== PLAYER JOURNAL (Recent) ==="]
        for e in recent_entries:
            parts.append(f"- [{e['category'].upper()}] {e['title']}: {e['content'][:100]}")

        if recent_decisions:
            parts.append("\n=== MAJOR DECISIONS ===")
            for d in recent_decisions:
                parts.append(f"- Situation: {d['situation']} → Chose: {d['choice_made']}")

        return "\n".join(parts)
