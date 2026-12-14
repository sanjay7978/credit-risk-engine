"""One resolver decides which bundle serves; status endpoints report it, and the registry follows."""

import logging
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import src.mlops.registry as registry
from backend.database import get_db
from backend.main import app
from backend.models import ModelLifecycleEvent, ModelRegistry
from src.mlops.bundle import ModelBundle
from src.mlops.registry import ensure_serving_bundle_registered, load_gate_results, resolve_active_champion_bundle
from src.predict import load_engine_artifacts

ROOT = Path(__file__).resolve().parent.parent
CHAMPION = ROOT / "models" / "bundles" / "champion-v1.0.0"
CHALLENGER = ROOT / "models" / "bundles" / "challenger-v2.0.0"


@pytest.fixture
def registry_db():
    """An empty, throwaway registry (SQLite) wired into the API in place of the real one."""
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    ModelRegistry.__table__.create(engine)
    ModelLifecycleEvent.__table__.create(engine)
    factory = sessionmaker(bind=engine, autoflush=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    yield factory
    app.dependency_overrides.pop(get_db, None)


client = TestClient(app)


def test_status_endpoints_report_the_bundle_that_serves(registry_db):
    serving = load_engine_artifacts()
    champion = client.get("/mlops/champion").json()
    assert champion["bundle_id"] == serving.bundle_id and champion["bundle_hash"] == serving.bundle_hash
    assert champion["serving"] is True
    ready = client.get("/readiness").json()["details"]
    assert ready["bundle_id"] == serving.bundle_id and ready["bundle_hash"] == serving.bundle_hash
    assert ready["registry"] == {"status": "champion", "is_active_champion": True}  # registered lazily by /mlops/champion


def test_champion_returns_gate_results_in_the_shape_the_model_page_reads(registry_db):
    gates = client.get("/mlops/champion").json()["gate_evaluation_results"]
    assert gates["all_passed"] is True and gates["evaluated_at"]
    assert len(gates["gates"]) == 5
    assert all(g["gate_name"] and g["passed"] is True and isinstance(g["reasons"], list) for g in gates["gates"].values())


def test_registration_is_idempotent_and_includes_gate_results(registry_db):
    first = ensure_serving_bundle_registered(db=registry_db())
    second = ensure_serving_bundle_registered(db=registry_db())
    with registry_db() as db:
        rows = db.query(ModelRegistry).all()
        events = [e.event_type for e in db.query(ModelLifecycleEvent).order_by(ModelLifecycleEvent.id)]
    assert first is not None and second is not None
    assert len(rows) == 1 and rows[0].is_active_champion and rows[0].status == "champion"
    assert rows[0].gate_evaluation_results["all_passed"] is True
    assert events == ["registered", "promoted_champion"]


def test_a_registered_bundle_without_gate_results_gets_them_filled_in(registry_db):
    bundle = resolve_active_champion_bundle()
    with registry_db() as db:
        registry.ModelRegistryManager(db=db).register_candidate(bundle, db=db)
    ensure_serving_bundle_registered(db=registry_db())
    with registry_db() as db:
        row = db.query(ModelRegistry).one()
        assert row.is_active_champion and row.gate_evaluation_results["all_passed"] is True


def test_registration_never_raises_when_the_database_is_down(monkeypatch):
    def down():
        raise RuntimeError("database is down")

    monkeypatch.setattr(registry, "SessionLocal", down)
    assert ensure_serving_bundle_registered() is None


def test_champion_endpoint_falls_back_to_the_bundle_files_when_the_registry_is_down():
    class Broken:
        def query(self, *_):
            raise RuntimeError("registry is down")

        def rollback(self):
            pass

    app.dependency_overrides[get_db] = lambda: Broken()
    try:
        body = client.get("/mlops/champion").json()
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert body["status"] == "champion_active_unregistered_db" and body["bundle_id"] == load_engine_artifacts().bundle_id
    assert body["gate_evaluation_results"]["all_passed"] is True


def test_promote_is_registry_bookkeeping_and_does_not_change_what_status_reports(registry_db, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "t-token")
    headers = {"X-Admin-Token": "t-token"}
    serving_before = client.get("/mlops/champion").json()["bundle_id"]
    with registry_db() as db:
        registry.ModelRegistryManager(db=db).register_candidate(ModelBundle.load(CHALLENGER), db=db)
    response = client.post("/mlops/promote", headers=headers, json={"bundle_id": "challenger-v2.0.0", "reason": "test promotion", "actor": "tester"})
    assert response.status_code == 200
    assert response.json()["serving_changed"] is False and "CHAMPION_BUNDLE_DIR" in response.json()["note"]
    # The registry now names the challenger champion, but the status pages still show what serves.
    champion = client.get("/mlops/champion").json()
    assert champion["bundle_id"] == serving_before == load_engine_artifacts().bundle_id
    assert champion["is_active_champion"] is False and champion["serving"] is True
    assert client.get("/readiness").json()["details"]["bundle_id"] == serving_before


def test_serving_follows_champion_bundle_dir_everywhere(monkeypatch, registry_db):
    monkeypatch.setenv("CHAMPION_BUNDLE_DIR", str(CHALLENGER))
    load_engine_artifacts.cache_clear()
    try:
        serving = load_engine_artifacts().bundle_id
        assert serving == "challenger-v2.0.0"
        assert resolve_active_champion_bundle().bundle_id == serving
        assert client.get("/readiness").json()["details"]["bundle_id"] == serving
        assert client.get("/mlops/champion").json()["bundle_id"] == serving
    finally:
        monkeypatch.delenv("CHAMPION_BUNDLE_DIR")
        load_engine_artifacts.cache_clear()


def test_gate_results_from_another_bundle_are_ignored(tmp_path):
    shutil.copy(CHAMPION / "gates_summary.json", tmp_path / "gates_summary.json")
    other = SimpleNamespace(bundle_dir=tmp_path, bundle_id="x", bundle_hash="0" * 64)
    assert load_gate_results(other) is None


# ---- B9: no silent fallback to the loose legacy artifacts ----

@pytest.fixture
def broken_bundle_models(tmp_path):
    """A models dir whose verified bundle is corrupt but which still has loose legacy artifacts."""
    models = ROOT / "models"
    shutil.copytree(models / "candidate", tmp_path / "candidate")
    for name in ("platt_calibrator.joblib", "model_metadata.json"):
        shutil.copy(models / name, tmp_path / name)
    (tmp_path / "bundle_manifest.json").write_text("{}")
    return str(tmp_path)


def test_a_bundle_that_fails_to_load_raises_unless_legacy_is_allowed(broken_bundle_models, monkeypatch, caplog):
    monkeypatch.delenv("ALLOW_LEGACY_ARTIFACTS", raising=False)
    with caplog.at_level(logging.ERROR, logger="src.predict"):
        with pytest.raises(Exception):
            load_engine_artifacts(broken_bundle_models)
    assert any(r.levelno == logging.ERROR and r.exc_info for r in caplog.records)


def test_legacy_fallback_works_only_with_the_flag_and_logs_at_error(broken_bundle_models, monkeypatch, caplog):
    monkeypatch.setenv("ALLOW_LEGACY_ARTIFACTS", "1")
    load_engine_artifacts.cache_clear()
    with caplog.at_level(logging.ERROR, logger="src.predict"):
        artifacts = load_engine_artifacts(broken_bundle_models)
    load_engine_artifacts.cache_clear()
    assert artifacts.bundle_hash is None and artifacts.model is not None
    assert [r for r in caplog.records if r.levelno == logging.ERROR and "falling back" in r.getMessage()]


def test_flag_must_be_exactly_one(broken_bundle_models, monkeypatch):
    monkeypatch.setenv("ALLOW_LEGACY_ARTIFACTS", "true")
    with pytest.raises(Exception):
        load_engine_artifacts(broken_bundle_models)
