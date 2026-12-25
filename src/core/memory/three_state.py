"""Three-State Memory Embedding Contracts & Staged Admission Gate.

Implements the core concepts from Randy's Notion research notes:
- ``Temporal Three-State Memory System``: major episodes keep three distinct
  channels sharing one stable ``episode_id``:
    - ``CONTENT``: observable events, choices, and outcomes (no invented feelings)
    - ``EXPERIENCE``: lived quality (mood, tension, owner-specific reaction)
    - ``PERSPECTIVE``: interpreted meaning (versioned via ``is_current`` and
      ``supersedes_id`` so "believed then" stays history without leaking as
      "believes now")
- ``Staged Memory Admission``: propose -> commit. Casual banter stays in
  disposable ``recent_history``; only consequential beats are promoted to KGK
  and Qdrant ``dnd_kgk_768``.
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from ..ai_clients import DecisionClient

_CONSEQUENTIAL_INTENTS = frozenset(
    {"combat", "investigate", "persuade", "cast", "use_item", "travel", "rule_change"}
)


class MemoryChannel(StrEnum):
    CONTENT = "content"
    EXPERIENCE = "experience"
    PERSPECTIVE = "perspective"


class EpisodeChannelRecord(BaseModel):
    """One typed channel belonging to a durable memory episode."""

    record_id: str = Field(default_factory=lambda: f"mem:{uuid.uuid4().hex[:12]}")
    episode_id: str
    channel: MemoryChannel
    owner_id: str = "party"
    text: str
    is_current: bool = True
    supersedes_id: str | None = None
    location: str = ""
    intent: str = "roleplay"
    metadata: dict[str, Any] = Field(default_factory=dict)

    def to_embedding_payload(self) -> dict[str, Any]:
        """Structured Qdrant payload keeping the vector strictly an index to durable state."""
        return {
            "text": self.text,
            "episode_id": self.episode_id,
            "channel": self.channel.value,
            "owner_id": self.owner_id,
            "is_current": self.is_current,
            "supersedes_id": self.supersedes_id or "",
            "location": self.location,
            "intent": self.intent,
            **self.metadata,
        }


class MemoryEpisode(BaseModel):
    """A durable three-state episode backed by one stable identity."""

    episode_id: str = Field(default_factory=lambda: f"ep:{uuid.uuid4().hex[:12]}")
    player_id: str = "player_1"
    location: str = ""
    intent: str = "roleplay"
    reason: str = ""
    channels: list[EpisodeChannelRecord] = Field(default_factory=list)

    def add_perspective_revision(
        self,
        *,
        new_text: str,
        owner_id: str | None = None,
    ) -> EpisodeChannelRecord:
        """Preserve the old Perspective as history and attach a new current one."""
        target_owner = owner_id or self.player_id
        prev_id: str | None = None
        for rec in self.channels:
            if (
                rec.channel == MemoryChannel.PERSPECTIVE
                and rec.owner_id == target_owner
                and rec.is_current
            ):
                rec.is_current = False
                prev_id = rec.record_id
        revised = EpisodeChannelRecord(
            episode_id=self.episode_id,
            channel=MemoryChannel.PERSPECTIVE,
            owner_id=target_owner,
            text=new_text.strip(),
            is_current=True,
            supersedes_id=prev_id,
            location=self.location,
            intent=self.intent,
        )
        self.channels.append(revised)
        return revised


class AdmissionProposal(BaseModel):
    """Candidate memory evaluated before touching KGK or Qdrant."""

    promote: bool = False
    reason: str = ""
    episode: MemoryEpisode | None = None


def build_three_state_episode(
    *,
    player_id: str,
    player_input: str,
    dm_reply: str,
    intent: str,
    location: str = "",
    scene_mood: str = "",
    roll_summary: str = "",
    reason: str = "",
) -> MemoryEpisode:
    """Build a three-state ``CONTENT`` / ``EXPERIENCE`` / ``PERSPECTIVE`` episode."""
    ep_id = f"ep:{uuid.uuid4().hex[:12]}"
    action = " ".join((player_input or "").split())[:200]
    reply = " ".join((dm_reply or "").split())[:320]
    loc_prefix = f"[{location}] " if location else ""

    content_parts = [f"{loc_prefix}Action: {action}"]
    if roll_summary:
        content_parts.append(f"Outcome: {roll_summary}")
    content_parts.append(f"Result: {reply}")

    exp_text = (
        f"{loc_prefix}Tone: {scene_mood or 'neutral'} | "
        f"During '{action[:100]}', the scene shifted with tension toward: {reply[:140]}"
    )
    persp_text = (
        f"{loc_prefix}Meaning to {player_id} ({intent}): "
        f"attempted '{action[:100]}' -> led to '{reply[:140]}'"
    )

    channels = [
        EpisodeChannelRecord(
            episode_id=ep_id,
            channel=MemoryChannel.CONTENT,
            owner_id="world",
            text=" | ".join(content_parts),
            location=location,
            intent=intent,
        ),
        EpisodeChannelRecord(
            episode_id=ep_id,
            channel=MemoryChannel.EXPERIENCE,
            owner_id=player_id,
            text=exp_text,
            location=location,
            intent=intent,
            metadata={"scene_mood": scene_mood},
        ),
        EpisodeChannelRecord(
            episode_id=ep_id,
            channel=MemoryChannel.PERSPECTIVE,
            owner_id=player_id,
            text=persp_text,
            location=location,
            intent=intent,
        ),
    ]
    return MemoryEpisode(
        episode_id=ep_id,
        player_id=player_id,
        location=location,
        intent=intent,
        reason=reason,
        channels=channels,
    )


async def evaluate_turn_admission(
    *,
    player_id: str,
    player_input: str,
    dm_reply: str,
    intent: str,
    location: str = "",
    scene_mood: str = "",
    roll_summary: str = "",
    director_updated: bool = False,
    decision_client: DecisionClient | None = None,
) -> AdmissionProposal:
    """Propose -> gate decision for promoting a turn to durable KGK + Qdrant memory.

    Fast deterministic signals promote immediately (zero extra tokens). Ambiguous
    roleplay turns ask the local Decision model (:8090) if available; when offline,
    pure casual chatter is kept only in disposable ``recent_history``.
    """
    reason = ""
    if roll_summary:
        reason = "dice_outcome"
    elif director_updated:
        reason = "director_beat"
    elif intent in _CONSEQUENTIAL_INTENTS:
        reason = f"intent:{intent}"
    elif decision_client is not None:
        prompt = (
            "Should this tabletop RPG exchange be saved as durable long-term campaign memory? "
            "Answer yes ONLY for promises, secrets, discoveries, relationship shifts, new facts, "
            "or major consequences. Answer no for casual banter or filler.\n"
            f"Player: {player_input}\nDM: {dm_reply[:300]}"
        )
        res = await decision_client.decide(prompt, kind="noul")
        if isinstance(res, dict):
            ans = res.get("answer")
            promote = (
                ans is True
                or (isinstance(ans, str) and ans.strip().lower() in ("yes", "true", "1"))
                or (isinstance(res.get("score"), (int, float)) and float(res["score"]) >= 0.7)
            )
            if promote:
                reason = "decision_gate"

    if not reason:
        return AdmissionProposal(promote=False, reason="ephemeral_chatter")

    ep = build_three_state_episode(
        player_id=player_id,
        player_input=player_input,
        dm_reply=dm_reply,
        intent=intent,
        location=location,
        scene_mood=scene_mood,
        roll_summary=roll_summary,
        reason=reason,
    )
    return AdmissionProposal(promote=True, reason=reason, episode=ep)
