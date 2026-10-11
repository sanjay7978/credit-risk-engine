"""Challenger model: credit-history features, versioned pipelines, and shadow scoring."""

import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import backend.shadow as shadow
from backend.database import SessionLocal
from backend.main import app
from backend.models import ShadowScore
from backend.schemas import ApplicantRequest
from src.features import FEATURE_PIPELINE_V1, FEATURE_PIPELINE_V2, build_features, build_features_for
from src.history import HISTORY_COLUMNS, attach_history, build_history_table, history_provided
from src.mlops.bundle import ModelBundle

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())
CHAMPION = Path("models/bundles/champion-v1.0.0")
CHALLENGER = Path("models/bundles/challenger-v2.0.0")
CHAMPION_HASH = "6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270"


def tiny_zip(path: Path) -> Path:
    """The five history tables for two applicants (1 with history, 2 with a future-dated row only)."""
    tables = {
        "bureau.csv": pd.DataFrame({
            "SK_ID_CURR": [1, 1, 2], "CREDIT_ACTIVE": ["Active", "Closed", "Active"], "DAYS_CREDIT": [-400, -1200, 5],
            "CREDIT_DAY_OVERDUE": [10, 0, 99], "AMT_CREDIT_SUM": [1000.0, 500.0, 100.0], "AMT_CREDIT_SUM_DEBT": [400.0, 0.0, 100.0],
            "AMT_CREDIT_SUM_OVERDUE": [50.0, 0.0, 10.0],
        }),
        "previous_application.csv": pd.DataFrame({"SK_ID_CURR": [1, 1], "NAME_CONTRACT_STATUS": ["Refused", "Approved"], "DAYS_DECISION": [-100, -400]}),
        "installments_payments.csv": pd.DataFrame({
            "SK_ID_CURR": [1, 1, 1, 1], "DAYS_INSTALMENT": [-100, -70, -40, -10], "DAYS_ENTRY_PAYMENT": [-100, -60, -40, -12],
            "AMT_INSTALMENT": [100.0] * 4, "AMT_PAYMENT": [100.0, 100.0, 50.0, 100.0],
        }),
        "POS_CASH_balance.csv": pd.DataFrame({"SK_ID_CURR": [1, 1], "MONTHS_BALANCE": [-2, -1], "SK_DPD": [0, 7]}),
        "credit_card_balance.csv": pd.DataFrame({
            "SK_ID_CURR": [1, 1], "MONTHS_BALANCE": [-2, -1], "AMT_BALANCE": [500.0, 250.0], "AMT_CREDIT_LIMIT_ACTUAL": [1000, 1000], "SK_DPD": [0, 3],
        }),
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, frame in tables.items():
            archive.writestr(name, frame.to_csv(index=False))
    return path


# ---- History features ----

def test_history_table_aggregates_only_past_records(tmp_path):
    table = build_history_table(tiny_zip(tmp_path / "h.zip"))
    one = table.loc[1]
    assert one["bureau_loans"] == 2 and one["bureau_active_loans"] == 1
    assert one["bureau_debt_to_credit"] == pytest.approx(0.4)
    assert one["prev_applications"] == 2 and one["prev_refused_share"] == pytest.approx(0.5)
    assert one["inst_late_share"] == pytest.approx(0.25) and one["inst_underpaid_share"] == pytest.approx(0.25)
    assert one["inst_mean_days_late"] == pytest.approx(2.5)
    assert one["pos_max_days_past_due"] == 7 and one["cc_max_days_past_due"] == 3
    assert one["cc_mean_utilisation"] == pytest.approx(0.375)
    # Applicant 2's only bureau record is dated after the application, so it is not used.
    assert 2 not in table.index


def test_no_records_means_zero_counts_and_unknown_rates(tmp_path):
    table = build_history_table(tiny_zip(tmp_path / "h.zip"))
    joined = attach_history(pd.DataFrame({"SK_ID_CURR": [1, 3]}), table)
    nobody = joined.iloc[1]
    assert nobody["bureau_loans"] == 0 and nobody["prev_applications"] == 0
    assert np.isnan(nobody["inst_late_share"]) and np.isnan(nobody["bureau_debt_to_credit"])


def test_history_is_optional_in_the_api_schema():
    sent = ApplicantRequest(**PRESETS["high_risk"]).to_applicant_dict()
    assert not set(HISTORY_COLUMNS) & set(sent)
    with_history = ApplicantRequest(**PRESETS["high_risk"], inst_late_share=0.3).to_applicant_dict()
    assert with_history["inst_late_share"] == 0.3
    assert bool(history_provided(pd.DataFrame([with_history])).iloc[0])
    with pytest.raises(ValueError):
        ApplicantRequest(**PRESETS["high_risk"], inst_late_share=1.5)


# ---- Versioned feature pipelines ----

def test_feature_pipelines_dispatch_by_version():
    frame = pd.DataFrame([PRESETS["medium_risk"]])
    pd.testing.assert_frame_equal(build_features_for(FEATURE_PIPELINE_V1, frame), build_features(frame))
    v2 = build_features_for(FEATURE_PIPELINE_V2, frame)
    assert set(HISTORY_COLUMNS) <= set(v2.columns) and v2[HISTORY_COLUMNS].isna().all(axis=None)
    with pytest.raises(ValueError):
        build_features_for("features_v9", frame)


def test_champion_is_unchanged_and_challenger_is_a_verified_v2_bundle():
    champion = ModelBundle.load(CHAMPION)
    assert champion.bundle_hash == CHAMPION_HASH and champion.feature_pipeline_version == FEATURE_PIPELINE_V1
    challenger = ModelBundle.load(CHALLENGER)
    assert challenger.feature_pipeline_version == FEATURE_PIPELINE_V2
    assert set(HISTORY_COLUMNS) <= set(challenger.feature_columns)
    challenger.dry_run_self_test()
    assert (CHALLENGER / "gates_summary.json").is_file()
    assert json.loads((CHALLENGER / "gates_summary.json").read_text())["all_passed"] is True


def test_worse_repayment_history_never_lowers_the_challenger_pd():
    challenger = ModelBundle.load(CHALLENGER)
    base = {**PRESETS["medium_risk"], "bureau_loans": 4, "prev_applications": 4}
    for feature, values in {"inst_late_share": [0, 0.1, 0.3, 0.6, 1.0], "prev_refused_share": [0, 0.25, 0.5, 1.0]}.items():
        pds = challenger.predict_calibrated_pd(pd.DataFrame([{**base, feature: v} for v in values]))
        assert all(b >= a - 1e-9 for a, b in zip(pds, pds[1:])), feature


# ---- Shadow scoring ----

def test_assessments_are_shadow_scored_without_changing_the_decision():
    response = client.post("/assess", json={**PRESETS["high_risk"], "inst_late_share": 0.4, "prev_refused_share": 0.6})
    assert response.status_code == 200
    body = response.json()
    with SessionLocal() as db:
        row = db.query(ShadowScore).filter_by(assessment_id=body["assessment_id"]).one()
    assert row.bundle_id == "challenger-v2.0.0" and row.history_provided is True
    assert 0 <= row.calibrated_pd <= 1 and row.latency_ms is not None
    detail = client.get(f"/history/{body['assessment_id']}").json()
    assert detail["shadow"]["bundle_id"] == "challenger-v2.0.0"
    assert detail["decision"] == body["decision"], "the champion's recorded decision stands"


def test_a_failing_challenger_never_affects_the_assessment(monkeypatch):
    def broken(_applicant):
        raise RuntimeError("challenger exploded")

    monkeypatch.setattr(shadow, "score_challenger", broken)
    response = client.post("/assess", json=PRESETS["medium_risk"])
    assert response.status_code == 200 and response.json()["decision"] == "MANUAL_REVIEW"
    detail = client.get(f"/history/{response.json()['assessment_id']}").json()
    assert detail["shadow"] is None


def test_shadow_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("ENABLE_SHADOW", "0")
    response = client.post("/assess", json=PRESETS["low_risk"])
    assert response.status_code == 200
    assert client.get(f"/history/{response.json()['assessment_id']}").json()["shadow"] is None


def test_shadow_summary_compares_champion_and_challenger():
    for preset in ("low_risk", "medium_risk", "high_risk"):
        assert client.post("/assess", json=PRESETS[preset]).status_code == 200
    summary = client.get("/mlops/shadow/summary").json()
    assert summary["status"] == "ok" and summary["challenger"]["bundle_id"] == "challenger-v2.0.0"
    live = summary["live"]
    matrix = live["decision_matrix"]
    assert sum(sum(row.values()) for row in matrix.values()) == live["scored"]
    agree = sum(matrix[d][d] for d in matrix)
    assert live["agreement_rate"] == pytest.approx(agree / live["scored"], abs=1e-4)
    assert summary["offline"]["metrics"]["challenger_v2_with_history"]["roc_auc"] > summary["offline"]["metrics"]["champion_v1"]["roc_auc"]
    assert summary["offline"]["gates"]["all_passed"] is True


# ---- Promotion is a serving setting ----

def test_champion_bundle_dir_switches_the_serving_model(monkeypatch):
    from src.mlops.registry import resolve_active_champion_bundle
    from src.predict import assess_applicant, load_engine_artifacts

    monkeypatch.setenv("CHAMPION_BUNDLE_DIR", str(CHALLENGER))
    load_engine_artifacts.cache_clear()
    try:
        artifacts = load_engine_artifacts()
        assert artifacts.bundle_id == "challenger-v2.0.0" and artifacts.feature_pipeline_version == FEATURE_PIPELINE_V2
        assert artifacts.model_version == "xgboost_history_v2"
        result = assess_applicant({**PRESETS["medium_risk"], "inst_late_share": 0.2})
        assert 0 <= result["pd"] <= 1 and result["bundle_id"] == "challenger-v2.0.0"
        assert resolve_active_champion_bundle().bundle_id == "challenger-v2.0.0"
        # The promoted model is not also shadow-scored against itself.
        assert shadow.challenger_bundle() is None
    finally:
        monkeypatch.delenv("CHAMPION_BUNDLE_DIR")
        load_engine_artifacts.cache_clear()
    assert load_engine_artifacts().bundle_id == "champion-v1.0.0"
    assert load_engine_artifacts().model_version == "xgboost_calibrated_v1"


def test_recorded_gate_results_belong_to_each_bundle():
    # The benchmark is not committed, so CI trusts these summaries only if they match the bundle.
    for path in (CHAMPION, CHALLENGER):
        summary = json.loads((path / "gates_summary.json").read_text())
        assert summary["bundle_hash"] == ModelBundle.load(path).bundle_hash
        assert summary["all_passed"] is True and len(summary["gates"]) == 5
        assert summary["benchmark"]["rows"] == 46127
