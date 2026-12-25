"""Focused test for the read-only /api/v2/diagnostics endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.app import app


def test_diagnostics_endpoint_returns_structured_snapshot(monkeypatch) -> None:
    monkeypatch.delenv("DND_INVITE_TOKEN", raising=False)
    client = TestClient(app)
    res = client.get("/api/v2/diagnostics")
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert "services" in data
    assert {"decision", "embeddings", "reranker", "qdrant"}.issubset(data["services"].keys())
    assert "kg" in data
    assert data["kg"]["collection"].startswith("dnd_")
    assert "director" in data
    assert "speech" in data
    assert "llm" in data
