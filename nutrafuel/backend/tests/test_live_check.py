"""Runs the live-check script against a FAKE OpenAI (no network), so the script and the provider's parsing are tested."""
import json

import httpx
import pytest

from app.ai.openai_provider import OpenAIProvider
from tools.live_check_openai import render, run_checks

KEY = "sk-test-SECRET-123"


class Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def chat(text):
    return {"model": "fake", "choices": [{"message": {"role": "assistant", "content": text}}]}


def fake_post(url, json=None, headers=None, timeout=None):
    body = json
    if url.endswith("/responses"):
        text = '{"name":"besan","per_100g":{"kcal":387,"protein_g":22.4,"carbs_g":57.8,"fat_g":6.7,"fiber_g":10.8},"source_url":"https://example.org/besan","note":"raw"}'
        return Resp(200, {"model": "fake", "output": [
            {"type": "web_search_call"},
            {"type": "message", "content": [{"type": "output_text", "text": text,
                                             "annotations": [{"type": "url_citation", "url": "https://example.org/besan"}]}]}]})
    system, user = body["messages"][0]["content"], body["messages"][-1]["content"]
    if "cooking-effect" in system:
        req = __import__("json").loads(user)
        if req["method"] == "deep fry":
            return Resp(200, chat('{"proposals":[{"ingredient":"ghee","retention":{},"consumed_fraction":0.15,"note":"most oil stays in the pan"}]}'))
        return Resp(200, chat('{"proposals":[{"ingredient":"toor dal","retention":{"protein_g":0.95},"consumed_fraction":1,"note":"sample"}]}'))
    if "swaps" in system:
        return Resp(200, chat('{"swaps":[{"original":"rice","replacement":"millets","reason":"more fibre"}]}'))
    return Resp(200, chat("ok"))


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    return OpenAIProvider()


def test_all_checks_pass_against_well_formed_responses(monkeypatch, provider):
    monkeypatch.setattr(httpx, "post", fake_post)
    results = run_checks(provider)
    assert [r["ok"] for r in results] == [True] * 5, [r["problems"] for r in results]
    lookup = results[3]["detail"]
    assert lookup["source_host"] == "example.org" and lookup["shape"]["annotation_types"] == ["url_citation"]
    assert KEY not in render(results, provider.model)


def test_bad_key_is_reported_without_leaking_it(monkeypatch, provider):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: Resp(401, {"error": {"message": "Incorrect API key provided"}}))
    results = run_checks(provider)
    assert results[0]["ok"] is False and "401" in results[0]["problems"][0]
    assert KEY not in render(results, provider.model)


def test_missing_oil_absorption_is_flagged(monkeypatch, provider):
    def post(url, json=None, **k):
        if not url.endswith("/responses") and "cooking-effect" in json["messages"][0]["content"]:
            return Resp(200, chat('{"proposals":[{"ingredient":"ghee","retention":{},"consumed_fraction":1,"note":"x"}]}'))
        return fake_post(url, json=json, **k)
    monkeypatch.setattr(httpx, "post", post)
    r = run_checks(provider, skip_lookup=True)
    assert r[1]["ok"] is False and r[3]["ok"] is None
