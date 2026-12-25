"""Server-side ElevenLabs TTS & STT adapter.

Mirrors CRS's ``speech_api.py`` pattern so API keys never reach the browser:
- TTS default: ``eleven_flash_v2_5`` (low latency, half credits)
- STT default: ``scribe_v1``
- Strips stage directions (``*...*``) and ``[cue: ...]`` tags before synthesis
- Maps mood/cue tags into ElevenLabs ``voice_settings``
"""

from __future__ import annotations

import os
import re
from typing import Any

import httpx

DEFAULT_DM_VOICE = "21m00Tcm4TlvDq8ikWAM"  # Rachel
DEFAULT_TTS_MODEL = "eleven_flash_v2_5"
DEFAULT_STT_MODEL = "scribe_v1"
MAX_TTS_CHARS = 2500

_STAGE_ACTION_RE = re.compile(r"\*[^*]+\*")
_CUE_TAG_RE = re.compile(r"\[cue:[^\]]+\]", re.IGNORECASE)

_CUE_VOICE_SETTINGS: dict[str, dict[str, float]] = {
    "tense": {"stability": 0.36, "similarity_boost": 0.78, "style": 0.38},
    "urgent": {"stability": 0.30, "similarity_boost": 0.78, "style": 0.50},
    "combat": {"stability": 0.28, "similarity_boost": 0.80, "style": 0.55},
    "hushed": {"stability": 0.60, "similarity_boost": 0.78, "style": 0.20},
    "eerie": {"stability": 0.55, "similarity_boost": 0.75, "style": 0.30},
    "warm": {"stability": 0.52, "similarity_boost": 0.82, "style": 0.26},
    "epic": {"stability": 0.42, "similarity_boost": 0.82, "style": 0.48},
}


def sanitize_tts_text(text: str) -> str:
    """Remove ``[cue: ...]`` tags and ``*stage directions*`` before sending to TTS."""
    cleaned = _CUE_TAG_RE.sub(" ", text or "")
    cleaned = _STAGE_ACTION_RE.sub(" ", cleaned)
    return " ".join(cleaned.split()).strip()


def voice_settings_for_cues(
    raw_text: str,
    *,
    cues: list[str] | None = None,
    emotion: str | None = None,
    base: dict[str, float] | None = None,
) -> dict[str, float]:
    """Derive ElevenLabs ``voice_settings`` from inline ``[cue: ...]`` tags or explicit emotion."""
    found: list[str] = []
    for match in _CUE_TAG_RE.findall(raw_text or ""):
        inner = match.split(":", 1)[1].rstrip("]")
        found.extend(tok.strip().lower() for tok in inner.split(",") if tok.strip())
    if cues:
        found.extend(c.strip().lower() for c in cues if c and c.strip())
    if emotion and emotion.strip():
        found.append(emotion.strip().lower())

    matched = [_CUE_VOICE_SETTINGS[k] for k in found if k in _CUE_VOICE_SETTINGS]
    if not matched:
        return dict(base) if base else {"stability": 0.48, "similarity_boost": 0.78, "style": 0.30}

    n = len(matched)
    return {
        "stability": round(sum(m["stability"] for m in matched) / n, 3),
        "similarity_boost": round(sum(m["similarity_boost"] for m in matched) / n, 3),
        "style": round(sum(m["style"] for m in matched) / n, 3),
    }


class SpeechService:
    """Thin async wrapper over ElevenLabs REST API."""

    def __init__(
        self,
        api_key: str | None = None,
        tts_model: str | None = None,
        stt_model: str | None = None,
        default_voice_id: str | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else os.getenv("ELEVENLABS_API_KEY", "")).strip()
        self.tts_model = (tts_model or os.getenv("ELEVENLABS_TTS_MODEL", DEFAULT_TTS_MODEL)).strip()
        self.stt_model = (stt_model or os.getenv("ELEVENLABS_STT_MODEL", DEFAULT_STT_MODEL)).strip()
        self.default_voice_id = (default_voice_id or os.getenv("ELEVENLABS_DM_VOICE_ID", DEFAULT_DM_VOICE)).strip()

    @property
    def enabled(self) -> bool:
        return os.getenv("SPEECH_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")

    @property
    def configured(self) -> bool:
        return self.enabled and bool(self.api_key)

    async def synthesize(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        model_id: str | None = None,
        emotion: str | None = None,
        cues: list[str] | None = None,
        base_settings: dict[str, float] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> bytes:
        if not self.configured:
            raise RuntimeError("ELEVENLABS_API_KEY is not configured on the server.")
        spoken = sanitize_tts_text(text)
        if not spoken:
            raise ValueError("No spoken text remains after stripping stage directions.")
        if len(spoken) > MAX_TTS_CHARS:
            spoken = spoken[:MAX_TTS_CHARS]

        target_voice = voice_id or self.default_voice_id
        settings = voice_settings_for_cues(text, cues=cues, emotion=emotion, base=base_settings)
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{target_voice}"
        payload: dict[str, Any] = {
            "text": spoken,
            "model_id": (model_id or "").strip() or self.tts_model,
            "voice_settings": settings,
        }
        async with httpx.AsyncClient(timeout=30.0, transport=transport) as client:
            resp = await client.post(
                url,
                headers={"xi-api-key": self.api_key, "Accept": "audio/mpeg"},
                json=payload,
            )
            resp.raise_for_status()
            return resp.content

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.webm",
        content_type: str = "audio/webm",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> str:
        if not self.configured:
            raise RuntimeError("ELEVENLABS_API_KEY is not configured on the server.")
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        url = "https://api.elevenlabs.io/v1/speech-to-text"
        async with httpx.AsyncClient(timeout=45.0, transport=transport) as client:
            resp = await client.post(
                url,
                headers={"xi-api-key": self.api_key},
                data={"model_id": self.stt_model},
                files={"file": (filename, audio_bytes, content_type)},
            )
            resp.raise_for_status()
            return str(resp.json().get("text", "")).strip()

    async def list_voices(self, *, transport: httpx.AsyncBaseTransport | None = None) -> list[dict[str, Any]]:
        if not self.configured:
            raise RuntimeError("ELEVENLABS_API_KEY is not configured on the server.")
        async with httpx.AsyncClient(timeout=15.0, transport=transport) as client:
            resp = await client.get(
                "https://api.elevenlabs.io/v1/voices",
                headers={"xi-api-key": self.api_key},
            )
            resp.raise_for_status()
            return [
                {
                    "voice_id": v.get("voice_id"),
                    "name": v.get("name"),
                    "labels": v.get("labels") or {},
                }
                for v in resp.json().get("voices", [])
            ]
