"""AI features: the project guide and decision letters, against a fake Claude client."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import backend.ai as ai
from backend.main import app

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())


def usage(**kw):
    return SimpleNamespace(input_tokens=kw.get("i", 100), output_tokens=kw.get("o", 50), cache_creation_input_tokens=0, cache_read_input_tokens=kw.get("r", 0))


def text_block(text, citations=None):
    return SimpleNamespace(type="text", text=text, citations=citations)


class FakeClaude:
    """Records each request and replies with the queued responses."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **params):
        self.calls.append(params)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def reply(*blocks, stop="end_turn", model="claude-opus-5-5", **u):
    return SimpleNamespace(content=list(blocks), stop_reason=stop, model=model, usage=usage(**u))


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    ai.GUIDE_LIMIT.reset()
    ai.LETTER_LIMIT.reset()
    ai.BUDGET.reset()
    monkeypatch.delenv("AI_GUIDE_RATE", raising=False)
    monkeypatch.delenv("AI_DAILY_BUDGET_USD", raising=False)
    monkeypatch.delenv("ENABLE_AI", raising=False)
    yield


@pytest.fixture
def claude(monkeypatch):
    def install(*replies):
        fake = FakeClaude(*replies)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
        monkeypatch.setattr(ai, "_client", lambda: fake)
        return fake
    return install


def ask(*turns):
    roles = ["user", "assistant"]
    return client.post("/ai/guide", json={"messages": [{"role": roles[i % 2], "content": t} for i, t in enumerate(turns)]})


# ---- Project guide ----

def test_guide_is_off_without_a_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert client.get("/ai/status").json()["enabled"] is False
    response = ask("What does this project do?")
    assert response.status_code == 503


def test_guide_answers_from_cached_documents_with_citations(claude):
    cite = SimpleNamespace(document_title="Calibration", cited_text="Platt scaling is fit on the validation split.")
    fake = claude(reply(text_block("It uses Platt scaling", [cite]), text_block(" fit on validation data.")))
    response = ask("How is the PD calibrated?")
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "It uses Platt scaling fit on validation data."
    assert body["sources"] == [{"document": "Calibration", "path": "docs/calibration.md"}]
    assert body["parts"][0]["citations"][0]["quote"].startswith("Platt scaling")

    sent = fake.calls[0]
    assert sent["model"] == "claude-opus-5-5" and sent["fallbacks"] == "default"
    assert sent["betas"] == [ai.FALLBACK_BETA]
    first = sent["messages"][0]["content"]
    docs = [b for b in first if b["type"] == "document"]
    assert docs and all(d["citations"] == {"enabled": True} for d in docs)
    assert "cache_control" in docs[-1] and not any("cache_control" in d for d in docs[:-1])
    assert first[-1] == {"type": "text", "text": "How is the PD calibrated?"}
    titles = [d["title"] for d in docs]
    assert titles[0].startswith("README") and not any("PROJECT_STATE" in d["context"] for d in docs)


def test_guide_keeps_the_conversation_and_the_cached_prefix(claude):
    fake = claude(reply(text_block("First.")), reply(text_block("Second.")))
    ask("Question one?")
    ask("Question one?", "First.", "Question two?")
    first, second = fake.calls
    assert first["messages"][0] == second["messages"][0], "the documents prefix is byte-identical across turns"
    assert second["messages"][1:] == [{"role": "assistant", "content": "First."}, {"role": "user", "content": "Question two?"}]


def test_guide_validates_the_conversation(claude):
    claude()
    assert ask("Hi", "Hello").status_code == 422  # must end with the visitor's question
    assert ask("x" * 1001).status_code == 422
    assert client.post("/ai/guide", json={"messages": []}).status_code == 422


def test_guide_rate_limit_and_daily_budget(claude, monkeypatch):
    claude(reply(text_block("a")), reply(text_block("b")))
    monkeypatch.setenv("AI_GUIDE_RATE", "2/600")
    assert ask("one?").status_code == 200
    assert ask("two?").status_code == 200
    limited = ask("three?")
    assert limited.status_code == 429 and "Try again" in limited.json()["detail"]

    ai.GUIDE_LIMIT.reset()
    monkeypatch.setenv("AI_DAILY_BUDGET_USD", "0")
    assert ask("four?").status_code == 429


def test_guide_refusal_and_service_failure(claude):
    claude(reply(stop="refusal"), RuntimeError("network down"))
    assert ask("Something odd").status_code == 422
    assert ask("How does it work?").status_code == 502


# ---- Decision letters ----

def record(preset):
    response = client.post("/assess", json=PRESETS[preset])
    assert response.status_code == 200
    return response.json()


def good_draft(codes):
    return {
        "subject": "About your loan application",
        "opening": "Thank you for applying. We can't approve your application right now.",
        "reasons": [{"code": c, "plain_explanation": "This tells a lender how comfortably repayments fit your budget."} for c in codes],
        "offer_summary": "",
        "next_steps": "Contact us with any questions; you can apply again later.",
        "closing": "Thank you for considering us.",
    }


def test_letters_only_for_declines_and_counteroffers():
    approved = record("low_risk")
    assert client.post(f"/history/{approved['assessment_id']}/letter").status_code == 409
    referred = record("medium_risk")
    response = client.post(f"/history/{referred['assessment_id']}/letter")
    assert response.status_code == 409 and "underwriter" in response.json()["detail"]
    assert client.post("/history/00000000-0000-0000-0000-000000000000/letter").status_code == 404


def test_declined_case_gets_an_ai_worded_letter_with_official_reasons(claude):
    case = record("high_risk")
    codes = [r["code"] for r in case["principal_reasons"]["reasons"]]
    fake = claude(reply(text_block(json.dumps(good_draft(list(reversed(codes)))))))
    response = client.post(f"/history/{case['assessment_id']}/letter")
    assert response.status_code == 201
    body = response.json()
    assert body["generated_by"] == "ai" and body["kind"] == "decline" and body["fallback_reason"] is None
    letter = body["letter"]
    assert [r["code"] for r in letter["reasons"]] == codes, "official order, whatever the model returned"
    assert [r["statement"] for r in letter["reasons"]] == [r["statement"] for r in case["principal_reasons"]["reasons"]]
    assert letter["offer"] is None and "675,000" in letter["text"]

    sent = fake.calls[0]
    schema = sent["output_config"]["format"]["schema"]
    assert schema["properties"]["reasons"]["items"]["properties"]["code"]["enum"] == codes
    prompt = sent["messages"][0]["content"]
    assert "%" not in prompt and "pd" not in prompt.lower(), "the model never sees the PD"

    detail = client.get(f"/history/{case['assessment_id']}").json()
    assert detail["letter"]["letter_id"] == body["letter_id"]
    assert detail["decision"] == "REJECT"


@pytest.mark.parametrize("problem, draft_change", [
    ("numbers", {"opening": "We can offer 300,000 instead."}),
    ("reasons", {"reasons": []}),
])
def test_invalid_drafts_fall_back_to_the_template(claude, problem, draft_change):
    case = record("high_risk")
    codes = [r["code"] for r in case["principal_reasons"]["reasons"]]
    claude(reply(text_block(json.dumps({**good_draft(codes), **draft_change}))))
    body = client.post(f"/history/{case['assessment_id']}/letter").json()
    assert body["generated_by"] == "template" and problem in body["fallback_reason"]
    assert body["letter"]["subject"] == "Your loan application"


def test_template_letter_without_ai_and_when_the_service_fails(claude, monkeypatch):
    case = record("high_risk")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    off = client.post(f"/history/{case['assessment_id']}/letter").json()
    assert off["generated_by"] == "template" and "not configured" in off["fallback_reason"]

    claude(RuntimeError("timeout"))
    failed = client.post(f"/history/{case['assessment_id']}/letter").json()
    assert failed["generated_by"] == "template" and "could not be reached" in failed["fallback_reason"]

    chose_template = client.post(f"/history/{case['assessment_id']}/letter", json={"use_ai": False}).json()
    assert chose_template["generated_by"] == "template" and chose_template["fallback_reason"] is None


def test_counteroffer_letter_carries_the_recorded_terms(claude):
    case = record("high_risk")
    offer = client.post("/assess/counteroffers", json={"applicant": PRESETS["high_risk"]}).json()["offers"][0]
    issued = client.post(f"/history/{case['assessment_id']}/counteroffer", json={"amount": offer["amount"], "months": offer["months"], "issued_by": "a.underwriter"})
    assert issued.status_code == 201
    codes = [r["code"] for r in case["principal_reasons"]["reasons"]]
    draft = {**good_draft(codes), "offer_summary": "We can offer you a smaller loan that you may accept or decline."}
    claude(reply(text_block(json.dumps(draft))))
    body = client.post(f"/history/{case['assessment_id']}/letter").json()
    assert body["kind"] == "counteroffer" and body["generated_by"] == "ai"
    terms = body["letter"]["offer"]
    record_offer = issued.json()
    assert terms == {"amount": record_offer["offered_amount"], "months": record_offer["months"], "apr": record_offer["apr"], "monthly_payment": record_offer["monthly_payment"]}
    assert f"{record_offer['offered_amount']:,.0f}" in body["letter"]["text"]
