"""Clients for the shared local inference servers (Decision, Embeddings, Reranker).

Defaults match the local machine's shared inference servers and are overridable via env:
- DECISION_URL  -> http://127.0.0.1:8090  (d3-flash-Artemis, /v1/systemone)
- EMBED_URL     -> http://127.0.0.1:8801/v1 (google/embeddinggemma-2, /embeddings)
- RERANK_URL    -> http://127.0.0.1:8804/v1 (bge-reranker-v2-m3, /rerank)

All clients fail cleanly (returning ``None`` or raising only when asked) so gameplay
degrades gracefully when an optional local server is stopped.
"""

from __future__ import annotations

import os
from typing import Any

import httpx


def openrouter_extra_body(base_url: str) -> dict[str, Any]:
    """Disable hidden reasoning tokens on OpenRouter so max_tokens isn't exhausted."""
    low = (base_url or "").lower()
    if "openrouter.ai" in low:
        return {"reasoning": {"enabled": False}}
    return {}


class DecisionClient:
    """Client for the local decision server (``/v1/systemone``)."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        raw_url = (base_url or os.getenv("DECISION_URL") or "http://127.0.0.1:8090").rstrip("/")
        if raw_url.endswith("/v1"):
            raw_url = raw_url[:-3]
        self.base_url = raw_url
        self.model = model or os.getenv("DECISION_MODEL") or os.getenv("DECIDE_MODEL") or "d3-flash-Artemis"
        self.timeout = timeout

    async def decide(
        self,
        prompt: str,
        *,
        kind: str = "choice",
        options: list[str] | None = None,
        state: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, Any] | None:
        """Send a typed decision request (``choice``, ``noul``, or ``score``) to ``/v1/systemone``."""
        q_spec: dict[str, Any] = {"type": kind, "prompt": prompt}
        if kind == "choice" and options:
            q_spec["criteria"] = {str(opt): str(opt) for opt in options}
        payload: dict[str, Any] = {
            "model": self.model,
            "state": state if state is not None else prompt,
            "questions": {"q": q_spec},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=transport) as client:
                resp = await client.post(f"{self.base_url}/v1/systemone", json=payload)
                resp.raise_for_status()
                body = resp.json()
                ans = (body.get("answers") or {}).get("q")
                if not isinstance(ans, dict):
                    return body
                ans_type = ans.get("type") or kind
                if ans_type == "noul" and isinstance(ans.get("noul"), (int, float)):
                    val = float(ans["noul"])
                    return {"answer": val >= 0.5, "score": val, "noul": val, "raw": ans}
                if ans_type == "choice":
                    return {
                        "choice": ans.get("choice"),
                        "answer": ans.get("choice"),
                        "confidence": ans.get("confidence", 0.0),
                        "probabilities": ans.get("probabilities"),
                        "raw": ans,
                    }
                return {"score": ans.get("score"), "raw": ans}
        except Exception as exc:
            print(f"[Decision] unavailable ({exc})")
            return None

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/health")
                return resp.status_code < 500
        except Exception:
            return False


class EmbeddingClient:
    """Client for OpenAI-compatible embeddings (``google/embeddinggemma-2``, 768-d)."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (
            base_url
            or os.getenv("EMBED_URL")
            or os.getenv("EMBED_BASE_URL")
            or "http://127.0.0.1:8801/v1"
        ).rstrip("/")
        self.model = model or os.getenv("EMBED_MODEL", "google/embeddinggemma-2")
        self.timeout = timeout

    async def embed(
        self,
        texts: list[str],
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> list[list[float]] | None:
        if not texts:
            return []
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=transport) as client:
                resp = await client.post(
                    f"{self.base_url}/embeddings",
                    json={"model": self.model, "input": texts},
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
                return [item["embedding"] for item in sorted(data, key=lambda x: x.get("index", 0))]
        except Exception as exc:
            print(f"[Embed] unavailable ({exc})")
            return None

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/models")
                return resp.status_code < 500
        except Exception:
            return False


class RerankClient:
    """Client for llama.cpp's ``/v1/rerank`` endpoint (``bge-reranker-v2-m3``)."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (base_url or os.getenv("RERANK_URL", "http://127.0.0.1:8804/v1")).rstrip("/")
        self.model = model or os.getenv("RERANK_MODEL", "bge-reranker-v2-m3")
        self.timeout = timeout

    async def rerank(
        self,
        query: str,
        documents: list[str],
        *,
        top_n: int = 6,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> list[tuple[int, float]] | None:
        """Return ``(original_index, score)`` sorted best-first, or ``None`` if unavailable."""
        if not documents:
            return []
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=transport) as client:
                resp = await client.post(
                    f"{self.base_url}/rerank",
                    json={
                        "model": self.model,
                        "query": query,
                        "documents": documents,
                        "top_n": min(top_n, len(documents)),
                    },
                )
                resp.raise_for_status()
                results = resp.json().get("results", [])
                ranked = [
                    (int(r["index"]), float(r.get("relevance_score", r.get("score", 0.0))))
                    for r in results
                ]
                ranked.sort(key=lambda pair: pair[1], reverse=True)
                return ranked
        except Exception as exc:
            print(f"[Rerank] unavailable ({exc})")
            return None

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/models")
                return resp.status_code < 500
        except Exception:
            return False
