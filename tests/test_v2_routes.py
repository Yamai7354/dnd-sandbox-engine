from fastapi.testclient import TestClient

from src.api.routes import app


def test_v2_ruleset_roll_and_clock_flow(monkeypatch):
    monkeypatch.delenv("DND_INVITE_TOKEN", raising=False)
    client = TestClient(app)

    presets = client.get("/api/v2/rulesets/presets")
    assert presets.status_code == 200
    assert any(p["id"] == "narrative_pbta" for p in presets.json()["presets"])

    switched = client.put("/api/v2/ruleset", json={"preset_id": "narrative_pbta"})
    assert switched.status_code == 200
    assert switched.json()["core_roll"] == "2d6"

    rolled = client.post("/api/v2/roll", json={"label": "Sneak", "modifier": 1})
    assert rolled.status_code == 200
    data = rolled.json()
    assert data["system"] == "2d6"
    assert len(data["rolls"]) == 2

    created = client.post(
        "/api/v2/clocks",
        json={"label": "Test Alarm", "segments": 2, "filled": 1, "consequence": "Guards arrive"},
    )
    assert created.status_code == 200
    clock_id = created.json()["id"]

    ticked = client.post(f"/api/v2/clocks/{clock_id}/tick", json={"amount": 1})
    assert ticked.status_code == 200
    assert ticked.json()["triggered"] is True

    client.delete(f"/api/v2/clocks/{clock_id}")
    client.put("/api/v2/ruleset", json={"preset_id": "dnd_5e_lite"})


def test_v2_invite_token_blocks_when_configured(monkeypatch):
    monkeypatch.setenv("DND_INVITE_TOKEN", "secret-123")
    client = TestClient(app)

    assert client.post("/api/v2/roll", json={"label": "Check"}).status_code == 401
    ok = client.post(
        "/api/v2/roll",
        json={"label": "Check"},
        headers={"X-DND-Token": "secret-123"},
    )
    assert ok.status_code == 200
