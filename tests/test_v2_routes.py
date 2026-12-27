from pathlib import Path

from core.database import PROJECT_ROOT, resolve_data_dir, resolve_database_url
from core.memory.hub import CampaignMemoryHub


def test_v2_ruleset_roll_and_clock_flow(isolated_client):
    client = isolated_client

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


def test_v2_invite_token_blocks_when_configured(isolated_client, monkeypatch):
    monkeypatch.setenv("DND_INVITE_TOKEN", "secret-123")
    client = isolated_client

    assert client.post("/api/v2/roll", json={"label": "Check"}).status_code == 401
    ok = client.post(
        "/api/v2/roll",
        json={"label": "Check"},
        headers={"X-DND-Token": "secret-123"},
    )
    assert ok.status_code == 200


def test_paths_resolve_identically_from_repo_root_and_src(monkeypatch):
    monkeypatch.delenv("DND_DATABASE_URL", raising=False)
    monkeypatch.setenv("DND_DATA_DIR", "data")

    monkeypatch.chdir(PROJECT_ROOT)
    root_data = resolve_data_dir()
    root_db = resolve_database_url()

    monkeypatch.chdir(PROJECT_ROOT / "src")
    src_data = resolve_data_dir()
    src_db = resolve_database_url()

    assert root_data == src_data == (PROJECT_ROOT / "data").resolve()
    assert root_db == src_db == f"sqlite:///{(PROJECT_ROOT / 'dnd_state.db').resolve().as_posix()}"


def test_isolated_app_does_not_open_live_db(isolated_app, isolated_data_dir):
    assert isolated_app.state.database_url == "injected"
    assert Path(isolated_app.state.data_dir) == isolated_data_dir.resolve()
    live_db = PROJECT_ROOT / "dnd_state.db"
    # Confirm isolated memory hub targets the temporary directory, not repo data/
    hub = CampaignMemoryHub("iso-check", data_root=isolated_data_dir, qdrant_url="", use_memory_only=True)
    assert isolated_data_dir.resolve() in hub.campaign_dir.resolve().parents
    assert hub.runtime_db_path != live_db
    hub.close()
