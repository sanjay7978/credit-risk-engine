"""API hardening: admin auth, no raw exception text, request IDs, NaN/Infinity, CORS, history filters."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as main
from backend.routers import assess as assess_router, health as health_router
from backend.main import app

client = TestClient(app)
ADMIN_ROUTES = {
    "/mlops/promote": {"bundle_id": "no-such-bundle", "reason": "test"},
    "/mlops/rollback": {"target_bundle_id": "no-such-bundle", "reason": "test"},
    "/mlops/outcomes": {"assessment_id": "no-such-assessment", "maturity_months": 12, "performance_status": "paid"},
}


@pytest.fixture
def applicant() -> dict:
    return json.loads(Path("backend/presets.json").read_text())["medium_risk"]


# --- S1: admin auth -----------------------------------------------------------------------

@pytest.mark.parametrize("path", ADMIN_ROUTES)
def test_admin_routes_disabled_without_configured_token(monkeypatch, path):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    for headers in ({}, {"X-Admin-Token": "anything"}):
        response = client.post(path, json=ADMIN_ROUTES[path], headers=headers)
        assert response.status_code == 503
        assert response.json()["detail"] == "Admin endpoints are disabled: ADMIN_TOKEN is not configured."
    monkeypatch.setenv("ADMIN_TOKEN", "")
    assert client.post(path, json=ADMIN_ROUTES[path]).status_code == 503


@pytest.mark.parametrize("path", ADMIN_ROUTES)
def test_admin_routes_reject_missing_or_wrong_token(monkeypatch, path):
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret-token")
    for headers in ({}, {"X-Admin-Token": "wrong"}):
        response = client.post(path, json=ADMIN_ROUTES[path], headers=headers)
        assert response.status_code == 401
        assert "www-authenticate" in response.headers
        assert "token" not in response.json()["detail"].lower() or "required" in response.json()["detail"].lower()


@pytest.mark.parametrize("path", ADMIN_ROUTES)
def test_admin_routes_accept_right_token(monkeypatch, path):
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret-token")
    response = client.post(path, json=ADMIN_ROUTES[path], headers={"X-Admin-Token": "s3cret-token"})
    assert response.status_code not in (401, 503)  # reached the business logic (unknown ids -> 404/400)


def test_other_routes_stay_public(monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    assert client.get("/health").status_code == 200
    assert client.get("/mlops/models").status_code == 200


# --- S4 / request IDs ---------------------------------------------------------------------

def test_request_id_is_generated_and_echoed():
    generated = client.get("/health").headers["x-request-id"]
    assert len(generated) == 32
    assert client.get("/health", headers={"X-Request-ID": "abc-123.x_y"}).headers["x-request-id"] == "abc-123.x_y"
    unsafe = client.get("/health", headers={"X-Request-ID": "bad id<script>"}).headers["x-request-id"]
    assert unsafe != "bad id<script>" and len(unsafe) == 32
    assert client.get("/health", headers={"X-Request-ID": "a" * 65}).headers["x-request-id"] != "a" * 65


def test_scoring_value_error_is_not_leaked(monkeypatch, applicant):
    def boom(*args, **kwargs):
        raise ValueError("Input X contains infinity or a value too large for dtype('float64')")

    monkeypatch.setattr(assess_router, "assess_applicant", boom)
    response = client.post("/assess", json=applicant, headers={"X-Request-ID": "rid-1"})
    assert response.status_code == 422
    assert "dtype" not in response.text and "Input X" not in response.text
    assert "request ID: rid-1" in response.json()["detail"]


def test_runtime_error_is_not_leaked(monkeypatch, applicant):
    def boom(*args, **kwargs):
        raise RuntimeError("secret internal path /srv/x")

    monkeypatch.setattr(assess_router, "assess_applicant", boom)
    response = client.post("/assess", json=applicant, headers={"X-Request-ID": "rid-2"})
    assert response.status_code == 500
    assert "secret" not in response.text and "request ID: rid-2" in response.json()["detail"]


def test_data_validation_error_text_is_kept(applicant):
    applicant["AMT_CREDIT"] = -5
    response = client.post("/assess/price", json={"applicant": applicant})
    assert response.status_code in (422, 400)


def test_unhandled_error_is_clean_500_with_cors(monkeypatch):
    class Boom:
        def exists(self):
            raise RuntimeError("database password is hunter2")

    monkeypatch.setattr(health_router, "PRESETS_PATH", Boom())
    origin = main.LOCAL_ORIGINS[0]
    response = TestClient(app, raise_server_exceptions=False).get(
        "/presets", headers={"Origin": origin, "X-Request-ID": "rid-3"}
    )
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error.", "request_id": "rid-3"}
    assert "hunter2" not in response.text
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["x-request-id"] == "rid-3"


# --- S5: CORS -----------------------------------------------------------------------------

def test_cors_has_no_wildcard_and_no_credentials():
    assert "*" not in main.LOCAL_ORIGINS
    response = client.get("/health", headers={"Origin": main.LOCAL_ORIGINS[0]})
    assert response.headers["access-control-allow-origin"] == main.LOCAL_ORIGINS[0]
    assert "access-control-allow-credentials" not in response.headers
    assert "access-control-allow-origin" not in client.get("/health", headers={"Origin": "https://evil.example"}).headers


# --- B5: NaN / Infinity -------------------------------------------------------------------

@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize("path", ["/assess/price", "/assess/counteroffers", "/assess/risk-map", "/assess/simulate", "/assess"])
def test_non_finite_numbers_are_rejected_with_422(applicant, path, token):
    applicant["AMT_CREDIT"] = "__X__"
    body = {"applicant": applicant}
    if path == "/assess":
        body = applicant
    elif path == "/assess/simulate":
        body["modifications"] = {"AMT_INCOME_TOTAL": "__X__"}
        applicant["AMT_CREDIT"] = 500000
    raw = json.dumps(body).replace('"__X__"', token)
    response = client.post(path, content=raw, headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert "dtype" not in response.text and "Input X" not in response.text


# --- B10: history filters -----------------------------------------------------------------

@pytest.mark.parametrize("query", ["decision=foo", "risk_category=foo"])
def test_history_rejects_unknown_filter_values(query):
    assert client.get(f"/history?{query}").status_code == 422


def test_history_accepts_known_filter_values():
    assert client.get("/history?decision=REJECT&risk_category=HIGH").status_code == 200


def test_database_error_is_a_generic_503_with_request_id(monkeypatch):
    from sqlalchemy.exc import OperationalError

    from backend.routers import reviews as reviews_router

    def boom(db):
        raise OperationalError("SELECT secret_table", {}, Exception("connection to 10.0.0.5 refused"))

    monkeypatch.setattr(reviews_router, "review_summary", boom)
    response = TestClient(app).get("/reviews/summary", headers={"X-Request-ID": "req-db-1"})
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert "req-db-1" in detail
    assert "secret_table" not in detail and "10.0.0.5" not in detail
