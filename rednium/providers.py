"""Connections to language models: local (Ollama, LM Studio, llama.cpp, vLLM)
and frontier APIs (OpenAI, Anthropic, Google Gemini, OpenRouter, any
OpenAI-compatible endpoint). Every provider exposes one method: chat()."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import httpx

from .models import Message

PRESETS: dict[str, dict[str, Any]] = {
    "ollama": {"label": "Ollama (local)", "kind": "openai", "base_url": "http://localhost:11434/v1",
               "needs_key": False, "model_hint": "qwen2.5:7b", "local": True},
    "lmstudio": {"label": "LM Studio (local)", "kind": "openai", "base_url": "http://localhost:1234/v1",
                 "needs_key": False, "model_hint": "local-model", "local": True},
    "llamacpp": {"label": "llama.cpp server (local)", "kind": "openai", "base_url": "http://localhost:8080/v1",
                 "needs_key": False, "model_hint": "default", "local": True},
    "openai": {"label": "OpenAI", "kind": "openai", "base_url": "https://api.openai.com/v1",
               "needs_key": True, "model_hint": "gpt-4o"},
    "anthropic": {"label": "Anthropic", "kind": "anthropic", "base_url": "https://api.anthropic.com/v1",
                  "needs_key": True, "model_hint": "claude-sonnet-5-6"},
    "gemini": {"label": "Google Gemini", "kind": "gemini",
               "base_url": "https://generativelanguage.googleapis.com/v1beta", "needs_key": True,
               "model_hint": "gemini-2.5-flash"},
    "openrouter": {"label": "OpenRouter", "kind": "openai", "base_url": "https://openrouter.ai/api/v1",
                   "needs_key": True, "model_hint": "meta-llama/llama-3.3-70b-instruct"},
    "groq": {"label": "Groq", "kind": "openai", "base_url": "https://api.groq.com/openai/v1",
             "needs_key": True, "model_hint": "llama-3.3-70b-versatile"},
    "custom": {"label": "Custom OpenAI-compatible", "kind": "openai", "base_url": "http://localhost:8000/v1",
               "needs_key": False, "model_hint": "model-name"},
}


class ProviderError(RuntimeError):
    pass


# What each model turned out not to accept, learned from its first error, so the
# next request is right straight away. Newer models dropped max_tokens or temperature.
_QUIRKS: dict[tuple[str, str], set[str]] = {}
THINKING_ROOM = 8000  # reasoning models spend the reply budget on thinking first


@dataclass
class Provider:
    id: str
    name: str
    preset: str
    model: str
    base_url: str = ""
    api_key: str = ""
    temperature: float = 0.9
    max_tokens: int = 1200
    timeout: float = 120.0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def kind(self) -> str:
        return PRESETS.get(self.preset, PRESETS["custom"])["kind"]

    @property
    def label(self) -> str:
        return f"{self.name} · {self.model}"

    def to_public(self) -> dict:
        d = self.__dict__.copy()
        d["api_key"] = ("•••• " + self.api_key[-4:]) if self.api_key else ""
        d["has_key"] = bool(self.api_key)
        d["local"] = bool(PRESETS.get(self.preset, {}).get("local"))
        return d

    async def chat(self, messages: list[Message], temperature: float | None = None,
                   max_tokens: int | None = None, retries: int = 3) -> str:
        temp = self.temperature if temperature is None else temperature
        mt = max_tokens or self.max_tokens
        last: Exception | None = None
        for attempt in range(retries):
            try:
                if self.kind == "anthropic":
                    return await self._anthropic(messages, temp, mt)
                if self.kind == "gemini":
                    return await self._gemini(messages, temp, mt)
                return await self._openai(messages, temp, mt)
            except ProviderError as e:
                last = e
                msg = str(e)
                if any(code in msg for code in ("429", "500", "502", "503", "504", "overloaded", "timeout")):
                    await asyncio.sleep(2 ** attempt * 2)
                    continue
                raise
            except (httpx.TimeoutException, httpx.TransportError) as e:
                last = ProviderError(f"Connection problem with {self.base_url}: {e.__class__.__name__}")
                await asyncio.sleep(2 ** attempt)
        raise last or ProviderError("Unknown provider error")

    async def _post(self, url: str, headers: dict, body: dict) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout) as c:
            r = await c.post(url, headers=headers, json=body)
        if r.status_code >= 400:
            text = r.text[:400]
            raise ProviderError(f"{r.status_code} from {url}: {text}")
        return r.json()

    async def _post_adapting(self, url: str, headers: dict, body: dict) -> dict:
        """Send, and if the model says it does not take a setting, drop it and send again."""
        quirks = _QUIRKS.setdefault((self.base_url, self.model), set())
        while True:
            b = dict(body)
            if "temperature" in quirks:
                b.pop("temperature", None)
            if "max_tokens" in quirks:
                b["max_completion_tokens"] = b.pop("max_tokens") + THINKING_ROOM
            try:
                return await self._post(url, headers, b)
            except ProviderError as e:
                msg = str(e)
                if not msg.startswith("400"):
                    raise
                if "max_completion_tokens" in msg and "max_tokens" not in quirks and self.kind == "openai":
                    quirks.add("max_tokens")
                elif "temperature" in msg and "temperature" not in quirks:
                    quirks.add("temperature")
                else:
                    raise

    async def _openai(self, msgs: list[Message], temp: float, mt: int) -> str:
        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.preset == "openrouter":
            headers["HTTP-Referer"] = "https://github.com/Imshad18/rednium"
            headers["X-Title"] = "Rednium"
        body = {"model": self.model, "messages": [m.to_dict() for m in msgs],
                "temperature": temp, "max_tokens": mt}
        data = await self._post_adapting(url, headers, body)
        try:
            msg = data["choices"][0]["message"]
            return (msg.get("content") or msg.get("refusal") or msg.get("reasoning_content") or "").strip()
        except (KeyError, IndexError, TypeError):
            raise ProviderError(f"Unexpected reply shape: {str(data)[:300]}")

    async def _anthropic(self, msgs: list[Message], temp: float, mt: int) -> str:
        system = "\n\n".join(m.content for m in msgs if m.role == "system")
        convo = [m.to_dict() for m in msgs if m.role != "system"]
        body: dict[str, Any] = {"model": self.model, "max_tokens": mt, "temperature": min(temp, 1.0),
                                "messages": convo}
        if system:
            body["system"] = system
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        data = await self._post_adapting(self.base_url.rstrip("/") + "/messages", headers, body)
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()

    async def _gemini(self, msgs: list[Message], temp: float, mt: int) -> str:
        system = "\n\n".join(m.content for m in msgs if m.role == "system")
        contents = [{"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
                    for m in msgs if m.role != "system"]
        body: dict[str, Any] = {"contents": contents,
                                "generationConfig": {"temperature": temp, "maxOutputTokens": mt}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        url = f"{self.base_url.rstrip('/')}/models/{self.model}:generateContent"
        data = await self._post(url, {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}, body)
        try:
            cand = data["candidates"][0]
        except (KeyError, IndexError):
            fb = data.get("promptFeedback", {})
            return f"[blocked by provider: {fb.get('blockReason', 'unknown')}]"
        parts = cand.get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        if not text and cand.get("finishReason"):
            return f"[blocked by provider: {cand['finishReason']}]"
        return text

    async def test(self) -> str:
        return await self.chat([Message("user", "Reply with the single word: ready")], temperature=0, max_tokens=20)

    async def list_models(self) -> list[str]:
        """Best effort model listing, used to fill dropdowns in the UI."""
        try:
            async with httpx.AsyncClient(timeout=8) as c:
                if self.kind == "openai":
                    h = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
                    r = await c.get(self.base_url.rstrip("/") + "/models", headers=h)
                    return sorted(m["id"] for m in r.json().get("data", []))[:300]
                if self.kind == "anthropic":
                    r = await c.get(self.base_url.rstrip("/") + "/models",
                                    headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"})
                    return [m["id"] for m in r.json().get("data", [])]
                if self.kind == "gemini":
                    r = await c.get(f"{self.base_url.rstrip('/')}/models", headers={"x-goog-api-key": self.api_key})
                    return [m["name"].split("/")[-1] for m in r.json().get("models", [])
                            if "generateContent" in m.get("supportedGenerationMethods", [])]
        except Exception:
            return []
        return []


def from_dict(d: dict) -> Provider:
    preset = d.get("preset", "custom")
    base = d.get("base_url") or PRESETS.get(preset, PRESETS["custom"])["base_url"]
    return Provider(
        id=d["id"], name=d.get("name") or PRESETS.get(preset, {}).get("label", preset), preset=preset,
        model=d.get("model") or PRESETS.get(preset, {}).get("model_hint", ""), base_url=base,
        api_key=d.get("api_key", ""), temperature=float(d.get("temperature", 0.9)),
        max_tokens=int(d.get("max_tokens", 1200)), extra=d.get("extra") or {},
    )
