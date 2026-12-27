import os
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from openai import AsyncOpenAI

from .ai_clients import openrouter_extra_body
from .diagnostics import trace_store


# ---------------------------------------------------------------------------
# LLM Routing Profiles
# ---------------------------------------------------------------------------
# Each profile defines where story tasks and logic tasks are sent.
# Profiles are loaded from env vars at startup and can be switched at runtime
# via POST /api/dev/llm/switch without restarting the server.
#
# story tasks : narration, DM responses, NPC dialogue, story arcs  (temp 0.8)
# villain task: reserved for high-chaos villain voice (temp 1.0)
# logic tasks : memory, parsing, intent, rules, combat adjudication (temp 0.3)
# ---------------------------------------------------------------------------

_STORY_TASKS = {"story", "villain"}  # "villain" reserved — higher temp (1.0) for chaos/unpredictability

# Per-task request timeouts (seconds).
# Story streams can be verbose; logic calls expect short structured output.
_STORY_TIMEOUT = 120.0
_LOGIC_TIMEOUT = 30.0

# ---------------------------------------------------------------------------
# Call log — ring buffer of recent LLM calls, exposed via GET /api/dev/logs
# ---------------------------------------------------------------------------
_call_log: deque = deque(maxlen=200)


def _build_profiles() -> dict:
    mac_url     = os.getenv("LM_STUDIO_STORY_URL") or os.getenv("LM_STUDIO_MACBOOK_URL") or "http://127.0.0.1:1234/v1"
    desktop_url = os.getenv("LM_STUDIO_DESKTOP_URL") or "http://127.0.0.1:5000/v1"

    mac_story_model     = os.getenv("STORY_MODEL",          "local-model")
    mac_logic_model     = os.getenv("LOGIC_MODEL",          "local-model")
    desktop_story_model = os.getenv("DESKTOP_STORY_MODEL",  "local-model")
    desktop_logic_model = os.getenv("DESKTOP_LOGIC_MODEL",  "local-model")

    cloud_story_url     = os.getenv("VOICE_URL") or os.getenv("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1"
    cloud_logic_url     = os.getenv("HELPER_URL") or cloud_story_url
    cloud_story_model   = os.getenv("VOICE_MODEL") or "deepseek/deepseek-chat"
    cloud_logic_model   = os.getenv("HELPER_MODEL") or cloud_story_model
    cloud_api_key       = os.getenv("OPENROUTER_API_KEY") or os.getenv("VOICE_API_KEY") or ""

    return {
        "mac": {
            "label":        "Mac (default)",
            "story_url":    mac_url,
            "logic_url":    mac_url,
            "story_model":  mac_story_model,
            "logic_model":  mac_logic_model,
            "story_key":    "lm-studio",
            "logic_key":    "lm-studio",
        },
        "desktop": {
            "label":        "Desktop",
            "story_url":    desktop_url,
            "logic_url":    desktop_url,
            "story_model":  desktop_story_model,
            "logic_model":  desktop_logic_model,
            "story_key":    "lm-studio",
            "logic_key":    "lm-studio",
        },
        "split": {
            "label":        "Split (story→Desktop, logic→Mac)",
            "story_url":    desktop_url,
            "logic_url":    mac_url,
            "story_model":  desktop_story_model,
            "logic_model":  mac_logic_model,
            "story_key":    "lm-studio",
            "logic_key":    "lm-studio",
        },
        "cloud": {
            "label":        "Cloud (Voice + Helper)",
            "story_url":    cloud_story_url,
            "logic_url":    cloud_logic_url,
            "story_model":  cloud_story_model,
            "logic_model":  cloud_logic_model,
            "story_key":    cloud_api_key or "not-set",
            "logic_key":    cloud_api_key or "not-set",
        },
    }


class ModelRouter:
    """
    Routes generation requests to LM Studio based on task type.
    Supports runtime profile switching via switch_profile().
    """

    def __init__(self):
        self.profiles = _build_profiles()
        default_profile = os.getenv("LLM_PROFILE", "").strip().lower()
        if default_profile in self.profiles:
            self._active = default_profile
        elif os.getenv("OPENROUTER_API_KEY") or os.getenv("VOICE_PROVIDER", "").lower() == "cloud":
            self._active = "cloud"
        else:
            self._active = "mac"
        self._apply_profile(self._active)
        self.comfyui_url = os.getenv("COMFYUI_DESKTOP_URL", "http://127.0.0.1:8188")

    # ------------------------------------------------------------------
    # Profile management
    # ------------------------------------------------------------------

    def _apply_profile(self, name: str) -> None:
        p = self.profiles[name]
        self.story_client = AsyncOpenAI(base_url=p["story_url"], api_key=p.get("story_key", "lm-studio"))
        self.logic_client = AsyncOpenAI(base_url=p["logic_url"], api_key=p.get("logic_key", "lm-studio"))
        self.story_url    = p["story_url"]
        self.logic_url    = p["logic_url"]
        self.story_model  = p["story_model"]
        self.logic_model  = p["logic_model"]
        self._active      = name

    def switch_profile(self, name: str) -> dict:
        """Hot-swap the active routing profile. Rebuilds from current env vars, then applies."""
        self.profiles = _build_profiles()
        if name not in self.profiles:
            raise ValueError(f"Unknown profile '{name}'. Available: {list(self.profiles)}")
        self._apply_profile(name)
        print(f"[LLM] Switched to profile '{name}' ({self.profiles[name]['label']})")
        return self.status()

    def set_model(self, role: str, model: str) -> dict:
        """Override the story or logic model name without changing the endpoint URL."""
        if role == "story":
            self.story_model = model
            print(f"[LLM] Story model → {model}")
        elif role == "logic":
            self.logic_model = model
            print(f"[LLM] Logic model → {model}")
        else:
            raise ValueError(f"Unknown role '{role}'. Use 'story' or 'logic'.")
        return self.status()

    def status(self) -> dict:
        """Return current routing state — surfaced by GET /api/dev/llm."""
        p = self.profiles[self._active]
        return {
            "active_profile": self._active,
            "label":          p["label"],
            "story_url":      p["story_url"],
            "logic_url":      p["logic_url"],
            "story_model":    self.story_model,
            "logic_model":    self.logic_model,
            "available":      {k: v["label"] for k, v in self.profiles.items()},
        }

    def get_call_log(self) -> list:
        """Return a snapshot of the LLM call log, newest first."""
        return list(reversed(_call_log))

    # ------------------------------------------------------------------
    # Internal routing
    # ------------------------------------------------------------------

    def _route(self, task_type: str):
        """Returns (client, model_name, temperature, timeout_s) for the given task."""
        if task_type in _STORY_TASKS:
            temp = 1.0 if task_type == "villain" else 0.8
            return self.story_client, self.story_model, temp, _STORY_TIMEOUT
        return self.logic_client, self.logic_model, 0.3, _LOGIC_TIMEOUT

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------

    async def generate_text(
        self,
        prompt: str,
        task_type: str = "story",
        system_prompt: str = "You are a D&D Assistant.",
        model_override: str | None = None,
    ) -> str:
        client, model, temp, timeout = self._route(task_type)
        if model_override:
            model = model_override
        t0 = time.monotonic()
        entry = {
            "id":                uuid.uuid4().hex[:8],
            "ts":                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task_type":         task_type,
            "model":             model,
            "system_prompt":     system_prompt[:200],
            "prompt":            prompt[:600],
            "response":          None,
            "duration_ms":       None,
            "ttft_ms":           None,
            "finish_reason":     None,
            "max_tokens":        None,
            "truncated":         False,
            "prompt_tokens":     None,
            "completion_tokens": None,
            "total_tokens":      None,
            "ok":                False,
            "error":             None,
            "error_type":        None,
            "streaming":         False,
        }
        try:
            url = self.story_url if task_type in _STORY_TASKS else self.logic_url
            extra = openrouter_extra_body(url)
            kwargs = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user",   "content": prompt},
                ],
                "temperature": temp,
                "timeout": timeout,
            }
            if extra:
                kwargs["extra_body"] = extra
            response = await client.chat.completions.create(**kwargs)
            choice = response.choices[0]
            text = choice.message.content
            fr = getattr(choice, "finish_reason", None)
            usage = getattr(response, "usage", None)
            entry["finish_reason"] = fr
            entry["truncated"] = fr == "length"
            if usage is not None:
                entry["prompt_tokens"] = getattr(usage, "prompt_tokens", None)
                entry["completion_tokens"] = getattr(usage, "completion_tokens", None)
                entry["total_tokens"] = getattr(usage, "total_tokens", None)
            entry["response"] = (text or "")[:1000]
            entry["ok"] = True
            return text
        except Exception as e:
            entry["error_type"] = type(e).__name__
            entry["error"] = str(e)[:400]
            print(f"[LLM] Error for task '{task_type}' (profile: {self._active}): {e}")
            raise RuntimeError(f"LLM generation failed for task '{task_type}': {e}") from e
        finally:
            entry["duration_ms"] = round((time.monotonic() - t0) * 1000)
            _call_log.append(entry)
            trace_store.record_llm_call(entry)
            trace_store.record_quick(
                kind="llm_call",
                label=f"{task_type}:{model}",
                anchor="llm_generate",
                status="failed" if not entry["ok"] else ("truncated" if entry["truncated"] else "ok"),
                duration_ms=entry["duration_ms"],
                detail={
                    "task_type": task_type,
                    "model": model,
                    "finish_reason": entry["finish_reason"],
                    "truncated": entry["truncated"],
                    "prompt_tokens": entry["prompt_tokens"],
                    "completion_tokens": entry["completion_tokens"],
                },
                reason=entry["error"] or "",
            )

    async def generate_text_stream(
        self,
        prompt: str,
        task_type: str = "story",
        system_prompt: str = "You are a D&D Assistant.",
        model_override: str | None = None,
        max_tokens: int | None = None,
    ):
        """Yields tokens for real-time streaming.

        Raises RuntimeError on failure rather than yielding an error token — this keeps
        error text out of the player-visible narrative and lets the route handler send a
        proper SSE error event instead.
        """
        client, model, temp, timeout = self._route(task_type)
        if model_override:
            model = model_override
        t0 = time.monotonic()
        entry = {
            "id":                uuid.uuid4().hex[:8],
            "ts":                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task_type":         task_type,
            "model":             model,
            "system_prompt":     system_prompt[:200],
            "prompt":            prompt[:600],
            "response":          None,
            "duration_ms":       None,
            "ttft_ms":           None,
            "finish_reason":     None,
            "max_tokens":        max_tokens,
            "truncated":         False,
            "prompt_tokens":     None,
            "completion_tokens": None,
            "total_tokens":      None,
            "ok":                False,
            "error":             None,
            "error_type":        None,
            "streaming":         True,
        }
        collected: list[str] = []
        try:
            url = self.story_url if task_type in _STORY_TASKS else self.logic_url
            extra = openrouter_extra_body(url)
            kwargs = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user",   "content": prompt},
                ],
                "temperature": temp,
                "timeout": timeout,
                "stream": True,
            }
            if extra:
                kwargs["extra_body"] = extra
            if max_tokens is not None:
                kwargs["max_tokens"] = max_tokens
            stream = await client.chat.completions.create(**kwargs)
            async for chunk in stream:
                usage = getattr(chunk, "usage", None)
                if usage is not None:
                    entry["prompt_tokens"] = getattr(usage, "prompt_tokens", entry["prompt_tokens"])
                    entry["completion_tokens"] = getattr(usage, "completion_tokens", entry["completion_tokens"])
                    entry["total_tokens"] = getattr(usage, "total_tokens", entry["total_tokens"])
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                fr = getattr(choice, "finish_reason", None)
                if fr:
                    entry["finish_reason"] = fr
                    if fr == "length":
                        entry["truncated"] = True
                content = getattr(choice.delta, "content", None)
                if content is not None:
                    if entry["ttft_ms"] is None:
                        entry["ttft_ms"] = round((time.monotonic() - t0) * 1000)
                    collected.append(content)
                    yield content
            entry["ok"] = True
        except Exception as e:
            entry["error_type"] = type(e).__name__
            entry["error"] = str(e)[:400]
            print(f"[LLM] Stream error for task '{task_type}' (profile: {self._active}): {e}")
            raise RuntimeError(f"LLM stream failed for task '{task_type}': {e}") from e
        finally:
            entry["response"] = "".join(collected)[:1000]
            entry["duration_ms"] = round((time.monotonic() - t0) * 1000)
            _call_log.append(entry)
            trace_store.record_llm_call(entry)
            trace_store.record_quick(
                kind="llm_stream",
                label=f"{task_type}:{model}",
                anchor="llm_stream",
                status="failed" if not entry["ok"] else ("truncated" if entry["truncated"] else "ok"),
                duration_ms=entry["duration_ms"],
                detail={
                    "task_type": task_type,
                    "model": model,
                    "finish_reason": entry["finish_reason"],
                    "max_tokens": max_tokens,
                    "truncated": entry["truncated"],
                    "ttft_ms": entry["ttft_ms"],
                    "prompt_tokens": entry["prompt_tokens"],
                    "completion_tokens": entry["completion_tokens"],
                },
                reason=entry["error"] or "",
            )

    async def generate_image(self, prompt: str, style: str = "base"):
        """Placeholder for ComfyUI image generation."""
        pass
