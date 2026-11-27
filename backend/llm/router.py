"""LLM router: Gemini primary, Groq fallback, SQLite cache, schema validation, degraded mode.

complete_json() never raises for provider problems. If both providers fail it returns a result
with degraded=True and data=None, and callers use deterministic templates instead.
"""
import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Optional, Type

import httpx
from pydantic import BaseModel, ValidationError

import config
from store import Store

RETRIABLE = {408, 429, 500, 502, 503, 504}


class ProviderError(Exception):
    def __init__(self, status: int, message: str = ""):
        super().__init__(f"{status}: {message}")
        self.status = status


@dataclass
class Provider:
    configured: Callable[[], bool]
    call: Callable[[str, float], str]  # (prompt, timeout) -> raw text


@dataclass
class LLMResult:
    data: Optional[BaseModel]
    provider: str  # gemini | groq | cache | none
    latency_ms: int
    cache_hit: bool = False
    degraded: bool = False
    fallback_reason: Optional[str] = None
    attempts: list = field(default_factory=list)

    def event_payload(self, agent: str) -> dict:
        return {"agent": agent, "provider": self.provider, "latency_ms": self.latency_ms,
                "cache_hit": self.cache_hit, "degraded": self.degraded,
                "fallback_reason": self.fallback_reason, "attempts": self.attempts}


def _gemini_call(prompt: str, timeout: float) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.gemini_model()}:generateContent"
    try:
        r = httpx.post(url, headers={"x-goog-api-key": config.gemini_key()}, timeout=timeout, json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}})
    except httpx.TimeoutException:
        raise ProviderError(408, "timeout")
    except httpx.HTTPError as e:
        raise ProviderError(503, str(e))
    if r.status_code != 200:
        raise ProviderError(r.status_code, r.text[:200])
    try:
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, ValueError):
        raise ProviderError(502, "unexpected Gemini response shape")


def _groq_call(prompt: str, timeout: float) -> str:
    try:
        r = httpx.post("https://api.groq.com/openai/v1/chat/completions", timeout=timeout,
                       headers={"Authorization": f"Bearer {config.groq_key()}"}, json={
                           "model": config.groq_model(), "temperature": 0.1,
                           "response_format": {"type": "json_object"},
                           "messages": [{"role": "user", "content": prompt}]})
    except httpx.TimeoutException:
        raise ProviderError(408, "timeout")
    except httpx.HTTPError as e:
        raise ProviderError(503, str(e))
    if r.status_code != 200:
        raise ProviderError(r.status_code, r.text[:200])
    try:
        return r.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError):
        raise ProviderError(502, "unexpected Groq response shape")


def default_providers() -> dict[str, Provider]:
    return {
        "gemini": Provider(lambda: bool(config.gemini_key()), _gemini_call),
        "groq": Provider(lambda: bool(config.groq_key()), _groq_call),
    }


def _extract_json(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    return m.group(1) if m else text


class LLMRouter:
    def __init__(self, store: Optional[Store] = None, providers: Optional[dict[str, Provider]] = None):
        self.store = store
        self.providers = providers or default_providers()

    def complete_json(self, agent: str, prompt: str, model_cls: Type[BaseModel], prefer: str = "gemini") -> LLMResult:
        t0 = time.time()
        schema = json.dumps(model_cls.model_json_schema())
        full_prompt = f"{prompt}\n\nReturn ONLY a JSON object matching this JSON schema:\n{schema}"
        key = hashlib.sha256(f"{agent}|{full_prompt}".encode()).hexdigest()

        if self.store:
            cached = self.store.cache_get(key)
            if cached:
                try:
                    data = model_cls.model_validate_json(cached)
                    return LLMResult(data, "cache", int((time.time() - t0) * 1000), cache_hit=True,
                                     attempts=[{"provider": "cache", "outcome": "hit"}])
                except ValidationError:
                    pass

        order = [prefer] + [p for p in self.providers if p != prefer]
        if any(self.providers.get(n) and self.providers[n].configured() for n in order):
            if self.store and not self.store.try_consume_llm_quota(config.max_daily_llm_calls()):
                return LLMResult(
                    None, "none", int((time.time() - t0) * 1000), degraded=True,
                    fallback_reason="quota_guard",
                    attempts=[{"provider": "quota_guard", "outcome": "cap_reached"}],
                )

        attempts: list[dict] = []
        reason: Optional[str] = None
        for name in order:
            prov = self.providers.get(name)
            if prov is None:
                continue
            if not prov.configured():
                attempts.append({"provider": name, "outcome": "not_configured"})
                reason = reason or f"{name}_not_configured"
                continue
            for try_no in range(2):
                try:
                    raw = prov.call(full_prompt, config.llm_timeout())
                    data = model_cls.model_validate_json(_extract_json(raw))
                except ProviderError as e:
                    attempts.append({"provider": name, "outcome": "error", "status": e.status})
                    if e.status in RETRIABLE and try_no == 0:
                        time.sleep(config.retry_wait())
                        continue
                    reason = f"{name}_{e.status}"
                    break
                except (ValidationError, ValueError):
                    attempts.append({"provider": name, "outcome": "invalid_json"})
                    reason = f"{name}_invalid_json"
                    break
                attempts.append({"provider": name, "outcome": "ok"})
                if self.store:
                    self.store.cache_put(key, data.model_dump_json())
                return LLMResult(data, name, int((time.time() - t0) * 1000),
                                 fallback_reason=reason if name != order[0] else None, attempts=attempts)

        return LLMResult(None, "none", int((time.time() - t0) * 1000), degraded=True,
                         fallback_reason=reason or "no_provider_configured", attempts=attempts)
