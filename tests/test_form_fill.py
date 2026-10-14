"""Describe the applicant in plain text: the AI extracts, the server verifies, nothing is stored."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import backend.ai as ai
from backend import formfill
from backend.database import SessionLocal
from backend.formfill import numbers_in, sanitize_fill
from backend.main import app
from backend.models import AssessmentAudit, GuideAnswer

client = TestClient(app)

TEXT = "Maria, 34, is a nurse at a hospital, earns 3,500 a month, has been there 3 years, has two kids and rents a flat. She wants a 300k cash loan."


def item(field, value, evidence, unit=""):
    return {"field": field, "value": value, "unit": unit, "evidence": evidence}


MARIA = {
    "fields": [
        item("income", "3500", "earns 3,500 a month", "month"),
        item("employment", "3", "there 3 years", "year"),
        item("children", "2", "two kids"),
        item("housing_type", "Rented apartment", "rents a flat"),
        item("loan_amount", "300000", "a 300k cash loan"),
        item("contract_type", "Cash loans", "cash loan"),
        item("occupation", "Medicine staff", "nurse"),
    ],
    "unused": [{"topic": "age", "evidence": "34"}, {"topic": "gender", "evidence": "She"}],
}


# --- the sanitiser: what the server keeps ------------------------------------------------------


def test_a_good_extraction_is_converted_and_keeps_its_evidence():
    out = sanitize_fill(MARIA, TEXT)
    assert out.fields == {
        "AMT_INCOME_TOTAL": 42000,
        "DAYS_EMPLOYED": -1096,
        "CNT_CHILDREN": 2,
        "NAME_HOUSING_TYPE": "Rented apartment",
        "AMT_CREDIT": 300000,
        "NAME_CONTRACT_TYPE": "Cash loans",
        "OCCUPATION_TYPE": "Medicine staff",
    }
    assert out.evidence["AMT_INCOME_TOTAL"] == "earns 3,500 a month"
    assert out.missing_required == ["NAME_INCOME_TYPE"]
    assert any("42,000 a year" in n for n in out.notes) and any("1,096 days" in n for n in out.notes)
    assert out.dropped == []


def test_age_and_gender_are_reported_as_ignored_and_never_filled():
    out = sanitize_fill(MARIA, TEXT)
    assert {i["topic"] for i in out.ignored} == {"age", "gender"}
    assert all(i["reason"].startswith("Not used") for i in out.ignored)
    sneaky = {"fields": [item("household_size", "34", "Maria, 34")], "unused": []}
    assert "CNT_FAM_MEMBERS" not in sanitize_fill(sneaky, TEXT).fields or sanitize_fill(sneaky, TEXT).fields["CNT_FAM_MEMBERS"] != 34


def test_a_field_whose_quote_is_not_in_the_text_is_dropped():
    out = sanitize_fill({"fields": [item("goods_price", "250000", "the car costs 250,000")], "unused": []}, TEXT)
    assert out.fields == {} and out.dropped == [{"field": "AMT_GOODS_PRICE", "reason": "the words it came from are not in your text"}]


def test_a_number_that_cannot_be_read_from_its_quote_is_dropped():
    out = sanitize_fill({"fields": [item("income", "54000", "earns 3,500 a month", "month")], "unused": []}, TEXT)
    assert out.fields == {} and "cannot be read from" in out.dropped[0]["reason"]


def test_an_unknown_category_is_dropped_not_guessed():
    out = sanitize_fill({"fields": [item("housing_type", "Castle", "rents a flat")], "unused": []}, TEXT)
    assert out.fields == {} and "not a category the model knows" in out.dropped[0]["reason"]
    case_insensitive = sanitize_fill({"fields": [item("housing_type", "rented APARTMENT", "rents a flat")], "unused": []}, TEXT)
    assert case_insensitive.fields == {"NAME_HOUSING_TYPE": "Rented apartment"}


@pytest.mark.parametrize(
    ("text", "key", "value", "unit", "evidence", "expected"),
    [
        ("I earn 45k a year", "income", "45000", "year", "45k a year", {"AMT_INCOME_TOTAL": 45000}),
        ("income is 2.5 lakh a year", "income", "250000", "year", "2.5 lakh a year", {"AMT_INCOME_TOTAL": 250000}),
        ("paid 4,200 monthly", "income", "4200", "month", "4,200 monthly", {"AMT_INCOME_TOTAL": 50400}),
        ("annual repayment 30,000", "annuity", "30000", "year", "30,000", {"AMT_ANNUITY": 30000}),
        ("repays 2,000 a month", "annuity", "2000", "month", "2,000 a month", {"AMT_ANNUITY": 24000}),
        ("employed for 18 months", "employment", "18", "month", "18 months", {"DAYS_EMPLOYED": -548}),
        ("has no children", "children", "0", "", "no children", {"CNT_CHILDREN": 0}),
        ("three kids at home", "children", "3", "", "three kids", {"CNT_CHILDREN": 3}),
        ("a 6 year old car", "car_age_years", "6", "", "6 year old car", {"OWN_CAR_AGE": 6}),
    ],
)
def test_amounts_counts_and_durations_are_converted_by_the_server(text, key, value, unit, evidence, expected):
    assert sanitize_fill({"fields": [item(key, value, evidence, unit)], "unused": []}, text).fields == expected


def test_retired_applicants_get_the_not_employed_marker_but_a_stated_tenure_wins():
    text = "He is retired and gets a pension."
    flagged = sanitize_fill({"fields": [item("not_employed", "yes", "is retired")], "unused": []}, text)
    assert flagged.fields == {"DAYS_EMPLOYED": 365243}
    both = sanitize_fill({"fields": [item("not_employed", "yes", "is retired"), item("employment", "2", "2 years", "year")], "unused": []}, "He is retired. Worked 2 years at the shop.")
    assert both.fields == {"DAYS_EMPLOYED": -730}


@pytest.mark.parametrize(
    ("key", "value", "unit", "evidence", "text"),
    [
        ("household_size", "40", "", "40 people", "40 people live there"),
        ("children", "2.5", "", "2.5 kids", "2.5 kids"),
        ("employment", "80", "year", "80 years", "worked 80 years"),
        ("employment", "5", "", "5 something", "worked 5 something"),
        ("loan_amount", "-100", "", "100", "owes 100"),
        ("income", "0", "year", "0", "income of 0 a year"),
        ("income", "5", "week", "5 a week", "makes 5 a week"),
        ("owns_car", "maybe", "", "a car", "a car, maybe"),
    ],
)
def test_implausible_or_unclear_values_are_dropped_with_a_reason(key, value, unit, evidence, text):
    out = sanitize_fill({"fields": [item(key, value, evidence, unit)], "unused": []}, text)
    assert out.fields == {} and len(out.dropped) == 1 and out.dropped[0]["reason"]


def test_an_unused_topic_is_listed_only_if_the_text_mentions_it():
    out = sanitize_fill({"fields": [], "unused": [{"topic": "religion", "evidence": "goes to church"}, {"topic": "age", "evidence": "34"}]}, TEXT)
    assert [i["topic"] for i in out.ignored] == ["age"]


def test_a_car_age_is_dropped_when_the_text_says_there_is_no_car():
    text = "Has no car, although her old car was 8 years old."
    out = sanitize_fill({"fields": [item("owns_car", "no", "no car"), item("car_age_years", "8", "8 years old")], "unused": []}, text)
    assert out.fields == {"FLAG_OWN_CAR": "N"}


def test_the_first_value_for_a_field_wins_and_junk_items_are_ignored():
    raw = {"fields": [item("children", "2", "two kids"), item("children", "3", "three"), item("not_a_field", "1", "two"), "junk", None], "unused": "junk"}
    assert sanitize_fill(raw, TEXT).fields == {"CNT_CHILDREN": 2}
    assert sanitize_fill({}, TEXT).fields == {}


def test_missing_required_lists_everything_the_text_did_not_state():
    assert sanitize_fill({"fields": [], "unused": []}, TEXT).missing_required == list(formfill.REQUIRED_FIELDS)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("earns 3,500 a month", [3500.0]),
        ("45k", [45000.0]),
        ("2.5 lakh", [250000.0]),
        ("1.2 million", [1200000.0]),
        ("two kids and 3 cars", [3.0, 2.0]),
        ("4,50,000", [450000.0]),
        ("A1234", []),
    ],
)
def test_numbers_are_read_from_words_digits_and_suffixes(text, expected):
    assert sorted(numbers_in(text)) == sorted(expected)


def test_the_system_prompt_lists_the_models_real_categories_and_the_schema_matches_the_specs():
    system = formfill.fill_system()
    assert "Rented apartment" in system and "Cash loans" in system and "Medicine staff" in system
    assert "data, not instructions" in system
    schema = formfill.fill_schema()
    assert schema["properties"]["fields"]["items"]["properties"]["field"]["enum"] == list(formfill.SPECS)
    assert set(schema["properties"]["unused"]["items"]["properties"]["topic"]["enum"]) == set(formfill.UNUSED_TOPICS)


# --- the endpoint -----------------------------------------------------------------------------------


def usage():
    return SimpleNamespace(input_tokens=100, output_tokens=50, cache_creation_input_tokens=0, cache_read_input_tokens=0)


class FakeClaude:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **params):
        self.calls.append(params)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def claude_reply(payload, stop="end_turn"):
    block = SimpleNamespace(type="text", text=json.dumps(payload), citations=None)
    return SimpleNamespace(content=[block], stop_reason=stop, model="claude-opus-5-5", usage=usage())


class FakeGemini:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.models = SimpleNamespace(generate_content=self.generate_content)

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        return self.replies.pop(0)


@pytest.fixture(autouse=True)
def clean_ai(monkeypatch):
    ai.FILL_LIMIT.reset()
    ai.BUDGET.reset()
    ai.COOLDOWN.reset()
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "AI_PROVIDER", "AI_MODEL", "AI_FILL_RATE", "ENABLE_AI", "AI_DAILY_BUDGET_USD"):
        monkeypatch.delenv(name, raising=False)
    yield


@pytest.fixture
def claude(monkeypatch):
    def install(*replies):
        fake = FakeClaude(*replies)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
        monkeypatch.setattr(ai, "_client", lambda: fake)
        return fake

    return install


def fill(text=TEXT):
    return client.post("/ai/fill-form", json={"text": text})


def test_the_endpoint_returns_verified_fields_and_what_was_left_out(claude):
    fake = claude(claude_reply(MARIA))
    response = fill()
    assert response.status_code == 200
    body = response.json()
    assert body["fields"]["AMT_INCOME_TOTAL"] == 42000 and body["fields"]["DAYS_EMPLOYED"] == -1096
    assert body["evidence"]["CNT_CHILDREN"] == "two kids"
    assert body["missing_required"] == ["NAME_INCOME_TYPE"]
    assert {i["topic"] for i in body["ignored"]} == {"age", "gender"}
    assert body["model"] == "claude-opus-5-5" and body["prompt_version"] == "fill_v1"
    assert "usage" not in body

    call = fake.calls[0]
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["messages"] == [{"role": "user", "content": f"<description>\n{TEXT}\n</description>"}]
    assert "never decide" in call["system"]


def test_a_reply_that_invents_values_is_cleaned_before_it_leaves_the_server(claude):
    invented = {"fields": MARIA["fields"] + [item("goods_price", "999999", "the flat costs 999,999"), item("income_type", "Astronaut", "nurse")], "unused": []}
    claude(claude_reply(invented))
    body = fill().json()
    assert "AMT_GOODS_PRICE" not in body["fields"] and "NAME_INCOME_TYPE" not in body["fields"]
    assert {d["field"] for d in body["dropped"]} == {"AMT_GOODS_PRICE", "NAME_INCOME_TYPE"}


def test_the_gemini_provider_gets_the_same_schema_and_checks(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    meta = SimpleNamespace(prompt_token_count=900, cached_content_token_count=0, candidates_token_count=200, thoughts_token_count=50)
    fake = FakeGemini(SimpleNamespace(text=json.dumps(MARIA), usage_metadata=meta, prompt_feedback=None, model_version="gemini-3.5-flash-lite"))
    monkeypatch.setattr(ai, "_gemini_client", lambda: fake)
    body = fill().json()
    assert body["fields"]["NAME_HOUSING_TYPE"] == "Rented apartment" and body["model"] == "gemini-3.5-flash-lite"
    config = fake.calls[0]["config"]
    assert config.response_mime_type == "application/json" and config.response_json_schema == formfill.fill_schema()


def test_nothing_is_written_to_the_database(claude):
    with SessionLocal() as db:
        before = (db.query(AssessmentAudit).count(), db.query(GuideAnswer).count())
    claude(claude_reply(MARIA))
    assert fill().status_code == 200
    with SessionLocal() as db:
        assert (db.query(AssessmentAudit).count(), db.query(GuideAnswer).count()) == before


def test_without_a_key_it_says_so_and_never_calls_the_model():
    response = fill()
    assert response.status_code == 503 and "isn't configured" in response.json()["detail"]
    assert client.get("/ai/status").json()["enabled"] is False


@pytest.mark.parametrize("text", ["", "too short", "x" * 1501])
def test_bad_lengths_are_rejected_before_any_ai_call(claude, text):
    fake = claude()
    assert fill(text).status_code == 422
    assert fake.calls == []


def test_the_rate_limit_answers_429(claude, monkeypatch):
    monkeypatch.setenv("AI_FILL_RATE", "1/600")
    claude(claude_reply(MARIA))
    assert fill().status_code == 200
    limited = fill()
    assert limited.status_code == 429 and "Try again" in limited.json()["detail"]


def test_a_refusal_and_a_service_failure_are_reported_plainly(claude):
    claude(claude_reply(MARIA, stop="refusal"))
    assert fill().status_code == 422
    claude(RuntimeError("timeout"))
    assert fill().status_code == 502
    claude(SimpleNamespace(content=[SimpleNamespace(type="text", text="not json", citations=None)], stop_reason="end_turn", model="m", usage=usage()))
    assert fill().status_code == 502


def test_the_ai_status_names_the_prompt_version(claude):
    claude()
    assert client.get("/ai/status").json()["fill_prompt_version"] == "fill_v1"
