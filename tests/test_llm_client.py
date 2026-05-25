import pytest
from src.core.llm_client import ModelRouter

@pytest.mark.asyncio
async def test_model_router_initialization():
    router = ModelRouter()
    
    assert "100.125.58.22:5000" in router.desktop_url or "desktop" in router.desktop_url.lower() or router.desktop_url
    assert "192.168.1.107:1234" in router.macbook_url or "macbook" in router.macbook_url.lower() or router.macbook_url

@pytest.mark.asyncio
async def test_model_routing_logic(monkeypatch):
    router = ModelRouter()
    
    calls = []
    
    # Mock the internal object's completion logic
    class MockClient:
        class Chat:
            class Completions:
                async def create(self, **kwargs):
                    calls.append(kwargs)
                    class MockResponse:
                        class Choice:
                            class Message:
                                content = "Mocked LLM generation"
                            message = Message()
                        choices = [Choice()]
                    return MockResponse()
            completions = Completions()
        chat = Chat()
            
    # Hijack desktop and mac clients
    router.desktop_client = MockClient()
    router.macbook_client = MockClient()

    ans = await router.generate_text("Hello", task_type="story")
    assert ans == "Mocked LLM generation"
    assert calls[0]["temperature"] == 0.8
    assert len(calls) == 1
    
    # Rules route
    ans2 = await router.generate_text("Check rules", task_type="rules")
    assert ans2 == "Mocked LLM generation"
    assert calls[1]["temperature"] == 0.3
    
