from llm.router import LLMRouter, Provider, ProviderError
from models import ExplanationSet
from store import Store


def providers(gemini, groq, g_cfg=True, q_cfg=True):
    return {"gemini": Provider(lambda: g_cfg, gemini), "groq": Provider(lambda: q_cfg, groq)}


OK = '{"explanations": {"a": "fine"}}'


def raise_status(code):
    def f(prompt, timeout):
        raise ProviderError(code, "x")
    return f


def test_gemini_success_and_cache():
    calls = []
    store = Store()
    r = LLMRouter(store, providers(lambda p, t: calls.append(1) or OK, raise_status(500)))
    first = r.complete_json("decision", "explain", ExplanationSet)
    assert first.provider == "gemini" and not first.cache_hit and first.data.explanations == {"a": "fine"}
    second = r.complete_json("decision", "explain", ExplanationSet)
    assert second.cache_hit and second.provider == "cache" and len(calls) == 1


def test_429_retries_then_fails_over_to_groq():
    n = {"g": 0}

    def gem(p, t):
        n["g"] += 1
        raise ProviderError(429, "rate limited")
    res = LLMRouter(None, providers(gem, lambda p, t: OK)).complete_json("decision", "x", ExplanationSet)
    assert res.provider == "groq" and n["g"] == 2  # one retry, then fallback
    assert res.fallback_reason == "gemini_429"
    assert [a["provider"] for a in res.attempts] == ["gemini", "gemini", "groq"]


def test_retry_succeeds_without_failover():
    n = {"g": 0}

    def gem(p, t):
        n["g"] += 1
        if n["g"] == 1:
            raise ProviderError(503, "busy")
        return OK
    res = LLMRouter(None, providers(gem, raise_status(500))).complete_json("d", "x", ExplanationSet)
    assert res.provider == "gemini" and not res.degraded


def test_invalid_json_moves_to_other_provider_and_code_fences_ok():
    res = LLMRouter(None, providers(lambda p, t: "not json", lambda p, t: "```json\n" + OK + "\n```")).complete_json(
        "d", "x", ExplanationSet)
    assert res.provider == "groq" and res.fallback_reason == "gemini_invalid_json"


def test_both_fail_is_degraded_not_exception():
    res = LLMRouter(None, providers(raise_status(429), raise_status(401))).complete_json("d", "x", ExplanationSet)
    assert res.degraded and res.data is None and res.provider == "none"


def test_no_keys_configured_is_degraded():
    res = LLMRouter(None, providers(lambda p, t: OK, lambda p, t: OK, False, False)).complete_json("d", "x", ExplanationSet)
    assert res.degraded and res.fallback_reason == "gemini_not_configured"


def test_prefer_groq_first():
    res = LLMRouter(None, providers(lambda p, t: OK, lambda p, t: OK)).complete_json("d", "x", ExplanationSet, prefer="groq")
    assert res.provider == "groq"
