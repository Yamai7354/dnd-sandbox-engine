import pytest
from fastapi.testclient import TestClient
from src.api.routes import app

client = TestClient(app)

def test_api_state_endpoint():
    response = client.get("/api/state")
    assert response.status_code == 200
    data = response.json()
    assert data["state"] == "Running"
    assert "currentLocation" in data
    assert "gold" in data

def test_websocket_connection():
    with client.websocket_connect("/api/ws/state") as websocket:
        data = websocket.receive_json()
        assert "currentLocation" in data
        assert "gold" in data
        assert "characterName" in data
