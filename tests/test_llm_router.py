import pytest

from trip_shared.llm import LLMClient, LLMError
from trip_shared.settings import Settings


def test_router_falls_from_groq_to_gemini():
    settings = Settings(groq_api_key="x", gemini_api_key="y")

    def groq(_prompt: str) -> str:
        raise RuntimeError("429 rate limit")

    def gemini(_prompt: str) -> str:
        return "from-gemini"

    client = LLMClient(settings=settings, groq=groq, gemini=gemini, ollama=lambda _: "from-ollama")
    assert client.complete("hello", purpose="test") == "from-gemini"
    assert client.last_result.provider == "gemini"


def test_router_falls_to_ollama_when_cloud_fails():
    settings = Settings(groq_api_key="x", gemini_api_key="y")

    def boom(_prompt: str) -> str:
        raise RuntimeError("down")

    client = LLMClient(settings=settings, groq=boom, gemini=boom, ollama=lambda _: "local")
    assert client.complete("hello") == "local"
    assert client.last_result.provider == "ollama"


def test_router_all_fail():
    settings = Settings()
    client = LLMClient(
        settings=settings,
        groq=lambda _: (_ for _ in ()).throw(RuntimeError("g")),
        gemini=lambda _: (_ for _ in ()).throw(RuntimeError("m")),
        ollama=lambda _: (_ for _ in ()).throw(RuntimeError("o")),
    )
    with pytest.raises(LLMError):
        client.complete("hello")
