import os
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from openai import AsyncOpenAI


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

    return {
        "mac": {
            "label":        "Mac (default)",
            "story_url":    mac_url,
            "logic_url":    mac_url,
            "story_model":  mac_story_model,
            "logic_model":  mac_logic_model,
        },
        "desktop": {
            "label":        "Desktop",
            "story_url":    desktop_url,
            "logic_url":    desktop_url,
            "story_model":  desktop_story_model,
            "logic_model":  desktop_logic_model,
        },
        "split": {
            "label":        "Split (story→Desktop, logic→Mac)",
            "story_url":    desktop_url,
            "logic_url":    mac_url,
            "story_model":  desktop_story_model,
            "logic_model":  mac_logic_model,
        },
    }


class ModelRouter:
    """
    Routes generation requests to LM Studio based on task type.
    Supports runtime profile switching via switch_profile().
    """

    def __init__(self):
        self.profiles = _build_profiles()
        self._active  = "mac"
        self._apply_profile(self._active)
        self.comfyui_url = os.getenv("COMFYUI_DESKTOP_URL", "http://127.0.0.1:8188")

    # ------------------------------------------------------------------
    # Profile management
    # ------------------------------------------------------------------

    def _apply_profile(self, name: str) -> None:
        p = self.profiles[name]
        self.story_client = AsyncOpenAI(base_url=p["story_url"], api_key="lm-studio")
        self.logic_client = AsyncOpenAI(base_url=p["logic_url"],  api_key="lm-studio")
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
    ) -> str:
        client, model, temp, timeout = self._route(task_type)
        t0 = time.monotonic()
        entry = {
            "id":            uuid.uuid4().hex[:8],
            "ts":            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task_type":     task_type,
            "model":         model,
            "system_prompt": system_prompt[:200],
            "prompt":        prompt[:600],
            "response":      None,
            "duration_ms":   None,
            "ok":            False,
            "error":         None,
            "streaming":     False,
        }
        try:
            response = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user",   "content": prompt},
                ],
                temperature=temp,
                timeout=timeout,
            )
            text = response.choices[0].message.content
            entry["response"] = text[:1000]
            entry["ok"] = True
            return text
        except Exception as e:
            entry["error"] = str(e)[:400]
            print(f"[LLM] Error for task '{task_type}' (profile: {self._active}): {e}")
            raise RuntimeError(f"LLM generation failed for task '{task_type}': {e}") from e
        finally:
            entry["duration_ms"] = round((time.monotonic() - t0) * 1000)
            _call_log.append(entry)

    async def generate_text_stream(
        self,
        prompt: str,
        task_type: str = "story",
        system_prompt: str = "You are a D&D Assistant.",
    ):
        """Yields tokens for real-time streaming.

        Raises RuntimeError on failure rather than yielding an error token — this keeps
        error text out of the player-visible narrative and lets the route handler send a
        proper SSE error event instead.
        """
        client, model, temp, timeout = self._route(task_type)
        t0 = time.monotonic()
        entry = {
            "id":            uuid.uuid4().hex[:8],
            "ts":            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task_type":     task_type,
            "model":         model,
            "system_prompt": system_prompt[:200],
            "prompt":        prompt[:600],
            "response":      None,
            "duration_ms":   None,
            "ok":            False,
            "error":         None,
            "streaming":     True,
        }
        collected: list[str] = []
        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user",   "content": prompt},
                ],
                temperature=temp,
                timeout=timeout,
                stream=True,
            )
            async for chunk in stream:
                content = chunk.choices[0].delta.content
                if content is not None:
                    collected.append(content)
                    yield content
            entry["ok"] = True
        except Exception as e:
            entry["error"] = str(e)[:400]
            print(f"[LLM] Stream error for task '{task_type}' (profile: {self._active}): {e}")
            raise RuntimeError(f"LLM stream failed for task '{task_type}': {e}") from e
        finally:
            entry["response"] = "".join(collected)[:1000]
            entry["duration_ms"] = round((time.monotonic() - t0) * 1000)
            _call_log.append(entry)

    async def generate_image(self, prompt: str, style: str = "base"):
        """Placeholder for ComfyUI image generation."""
        pass
