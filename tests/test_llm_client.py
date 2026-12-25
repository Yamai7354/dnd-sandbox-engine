import pytest
from src.core.llm_client import ModelRouter

@pytest.mark.asyncio
async def test_model_router_initialization():
    router = ModelRouter()

    status = router.status()
    assert status["story_url"]
    assert status["logic_url"]
    assert status["story_model"]
    assert status["logic_model"]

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
            
    router.story_client = MockClient()
    router.logic_client = MockClient()

    ans = await router.generate_text("Hello", task_type="story")
    assert ans == "Mocked LLM generation"
    assert calls[0]["temperature"] == 0.8
    assert len(calls) == 1
    
    ans2 = await router.generate_text("Check rules", task_type="rules")
    assert ans2 == "Mocked LLM generation"
    assert calls[1]["temperature"] == 0.3
    
