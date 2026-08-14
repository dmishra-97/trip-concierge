from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from trip_shared.settings import Settings, get_settings

logger = logging.getLogger(__name__)

CompleteFn = Callable[[str], str]


class LLMError(RuntimeError):
    def __init__(self, provider: str, message: str):
        super().__init__(f"{provider}: {message}")
        self.provider = provider


@dataclass
class LLMResult:
    text: str
    provider: str
    latency_ms: float
    estimated_cost_usd: float = 0.0


class LLMClient:
    """Groq → Gemini → Ollama fallback chain. Tests inject complete()."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        groq: CompleteFn | None = None,
        gemini: CompleteFn | None = None,
        ollama: CompleteFn | None = None,
        stub: CompleteFn | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._groq = groq
        self._gemini = gemini
        self._ollama = ollama
        self._stub = stub
        self.last_result: LLMResult | None = None

    def complete(self, prompt: str, *, purpose: str = "default") -> str:
        started = time.perf_counter()
        if self._stub is not None:
            text = self._stub(prompt)
            self.last_result = LLMResult(
                text=text,
                provider="stub",
                latency_ms=(time.perf_counter() - started) * 1000,
            )
            logger.info("llm purpose=%s provider=stub latency_ms=%.1f", purpose, self.last_result.latency_ms)
            return text

        errors: list[str] = []
        for name, fn, enabled in (
            ("groq", self._call_groq, bool(self.settings.groq_api_key) or self._groq),
            ("gemini", self._call_gemini, bool(self.settings.gemini_api_key) or self._gemini),
            ("ollama", self._call_ollama, True),
        ):
            if not enabled:
                continue
            try:
                call_started = time.perf_counter()
                text = fn(prompt)
                latency = (time.perf_counter() - call_started) * 1000
                cost = {"groq": 0.0, "gemini": 0.0, "ollama": 0.0}[name]
                self.last_result = LLMResult(
                    text=text, provider=name, latency_ms=latency, estimated_cost_usd=cost
                )
                logger.info(
                    "llm purpose=%s provider=%s latency_ms=%.1f cost_usd=%.4f",
                    purpose,
                    name,
                    latency,
                    cost,
                )
                return text
            except Exception as exc:  # noqa: BLE001 — fallback is the product behavior
                errors.append(f"{name}: {exc}")
                logger.warning("llm provider %s failed: %s", name, exc)

        raise LLMError("all", "no provider succeeded: " + "; ".join(errors))

    def _call_groq(self, prompt: str) -> str:
        if self._groq:
            return self._groq(prompt)
        resp = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.settings.groq_api_key}"},
            json={
                "model": self.settings.groq_model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
            },
            timeout=30.0,
        )
        if resp.status_code >= 400:
            raise LLMError("groq", f"HTTP {resp.status_code}: {resp.text[:200]}")
        return resp.json()["choices"][0]["message"]["content"]

    def _call_gemini(self, prompt: str) -> str:
        if self._gemini:
            return self._gemini(prompt)
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.gemini_model}:generateContent"
        )
        resp = httpx.post(
            url,
            params={"key": self.settings.gemini_api_key},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=30.0,
        )
        if resp.status_code >= 400:
            raise LLMError("gemini", f"HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]

    def _call_ollama(self, prompt: str) -> str:
        if self._ollama:
            return self._ollama(prompt)
        resp = httpx.post(
            f"{self.settings.ollama_base_url}/api/generate",
            json={"model": self.settings.ollama_model, "prompt": prompt, "stream": False},
            timeout=60.0,
        )
        if resp.status_code >= 400:
            raise LLMError("ollama", f"HTTP {resp.status_code}: {resp.text[:200]}")
        return resp.json().get("response", "")
