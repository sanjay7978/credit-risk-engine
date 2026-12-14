"""Rate limits per client IP, the trustworthy client-IP lookup, the batch cap and the persisted AI budget."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import backend.ai as ai
from backend.main import app
from backend.ratelimit import SlidingWindowLimiter

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())
ORIGIN = "http://localhost:5173"


def simulate(headers=None):
    body = {"applicant": PRESETS["low_risk"], "modifications": {}}
    return client.post("/assess/simulate", json=body, headers={"Origin": ORIGIN, **(headers or {})})


def test_429_carries_retry_after_and_cors(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LIGHT", "2/60")
    assert simulate().status_code == 200
    assert simulate().status_code == 200
    limited = simulate()
    assert limited.status_code == 429
    assert 1 <= int(limited.headers["retry-after"]) <= 60
    assert "Try again" in limited.json()["detail"]
    assert limited.headers["access-control-allow-origin"] == ORIGIN


def test_groups_have_their_own_limits(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LIGHT", "1/60")
    monkeypatch.setenv("RATE_LIMIT_HEAVY", "1/60")
    monkeypatch.setenv("RATE_LIMIT_WRITE", "1/60")
    assert simulate().status_code == 200
    assert simulate().status_code == 429
    # other groups are untouched by the light group, and each limits on its own
    body = {"applicant": PRESETS["low_risk"]}
    assert client.post("/assess/counteroffers", json=body).status_code != 429
    assert client.post("/assess/counteroffers", json=body).status_code == 429
    assert client.post("/assess", json=PRESETS["low_risk"]).status_code == 200
    assert client.post("/assess", json=PRESETS["low_risk"]).status_code == 429


def test_buckets_are_per_ip_and_a_spoofed_leftmost_forwarded_for_does_not_help(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LIGHT", "1/60")
    assert simulate({"X-Forwarded-For": "1.1.1.1, 9.9.9.9"}).status_code == 200
    assert simulate({"X-Forwarded-For": "2.2.2.2, 9.9.9.9"}).status_code == 429  # same proxy-appended address
    assert simulate({"X-Forwarded-For": "2.2.2.2, 8.8.8.8"}).status_code == 200  # a different real client


def test_client_ip_header_is_honoured_and_invalid_values_ignored(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LIGHT", "1/60")
    assert simulate({"CF-Connecting-IP": "203.0.113.5", "X-Forwarded-For": "9.9.9.9"}).status_code == 200
    assert simulate({"CF-Connecting-IP": "203.0.113.5", "X-Forwarded-For": "8.8.8.8"}).status_code == 429
    assert simulate({"CF-Connecting-IP": "203.0.113.6"}).status_code == 200
    # an invalid value falls back to the forwarded address
    assert simulate({"CF-Connecting-IP": "not-an-ip; DROP", "X-Forwarded-For": "9.9.9.9"}).status_code == 200
    assert simulate({"CF-Connecting-IP": "not-an-ip", "X-Forwarded-For": "9.9.9.9"}).status_code == 429
    # a custom header name replaces the default one
    monkeypatch.setenv("CLIENT_IP_HEADER", "x-real-edge-ip")
    assert simulate({"X-Real-Edge-IP": "198.51.100.1"}).status_code == 200
    assert simulate({"X-Real-Edge-IP": "198.51.100.1", "CF-Connecting-IP": "203.0.113.77"}).status_code == 429


def test_limiter_is_bounded_and_can_be_disabled(monkeypatch):
    small = SlidingWindowLimiter(max_keys=3)
    for index in range(10):
        assert small.hit(f"k{index}", 1, 60) == 0
    assert len(small._hits) == 3
    monkeypatch.setenv("RATE_LIMIT_LIGHT", "1/60")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "0")
    assert simulate().status_code == 200
    assert simulate().status_code == 200


def test_batch_cap_defaults_to_25_and_is_configurable(monkeypatch):
    applicants = [PRESETS["low_risk"]] * 26
    response = client.post("/assess/batch", json={"applicants": applicants})
    assert response.status_code == 422 and "at most 25" in json.dumps(response.json())
    monkeypatch.setenv("BATCH_MAX_APPLICANTS", "2")
    assert client.post("/assess/batch", json={"applicants": applicants[:3]}).status_code == 422
    assert client.post("/assess/batch", json={"applicants": applicants[:2]}).status_code == 200


# ---- AI daily budget persisted in the database ----


@pytest.fixture
def claude(monkeypatch):
    ai.BUDGET.reset()
    ai.GUIDE_LIMIT.reset()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    for name in ("AI_PROVIDER", "AI_MODEL", "GEMINI_API_KEY", "ENABLE_AI", "AI_GUIDE_RATE"):
        monkeypatch.delenv(name, raising=False)
    calls = []

    def create(**params):
        calls.append(params)
        usage = SimpleNamespace(input_tokens=100_000, output_tokens=0, cache_creation_input_tokens=0, cache_read_input_tokens=0)
        block = SimpleNamespace(type="text", text="answer", citations=None)
        return SimpleNamespace(content=[block], stop_reason="end_turn", model="claude-opus-5-5", usage=usage)

    monkeypatch.setattr(ai, "_client", lambda: SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create))))
    yield calls
    ai.BUDGET.reset()


def ask(text):
    return client.post("/ai/guide", json={"messages": [{"role": "user", "content": text}]})


def test_ai_budget_survives_a_restart_and_blocks_once_reached(claude, monkeypatch):
    monkeypatch.setenv("AI_DAILY_BUDGET_USD", "0.50")  # one call costs $0.40
    assert ask("rate-limit budget question one?").status_code == 200
    assert ask("rate-limit budget question two?").status_code == 200  # 0.40 < 0.50
    restarted = ai.DailyBudget()  # a fresh process has no memory of the spend
    assert restarted.snapshot()["spent_usd"] == pytest.approx(0.80)
    monkeypatch.setattr(ai, "BUDGET", restarted)
    blocked = ask("rate-limit budget question three?")
    assert blocked.status_code == 429 and "budget" in blocked.json()["detail"]
    assert len(claude) == 2, "the provider is not called once the budget is spent"


def test_ai_budget_fails_closed_when_the_database_is_down(claude, monkeypatch):
    def broken(self):
        raise RuntimeError("database down")

    monkeypatch.setattr(ai.DailyBudget, "_spent", broken)
    response = ask("rate-limit fail-closed question?")
    assert response.status_code == 429
    assert claude == [], "no provider call without a readable budget"
    assert ai.BUDGET.snapshot()["spent_usd"] is None
