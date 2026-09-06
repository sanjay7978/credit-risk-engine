"""Unit tests for data and prediction drift monitoring (src/monitoring.py)."""

import numpy as np
import pandas as pd
import pytest

from src.monitoring import (
    PSI_MODERATE_THRESHOLD,
    PSI_STABLE_THRESHOLD,
    calculate_psi,
    monitor_feature_drift,
    monitor_prediction_drift,
)


def test_psi_identical_distributions_returns_stable():
    """Identical distributions should produce a negligible PSI (< 0.05)."""
    np.random.seed(42)
    dist = np.random.normal(loc=0.0, scale=1.0, size=2000)
    result = calculate_psi(dist, dist)

    assert result["psi"] < 0.02
    assert result["status"] == "stable"
    assert "PSI < 0.10" in result["interpretation"]


def test_psi_shifted_distribution_triggers_significant_shift():
    """A heavily shifted distribution should trigger a significant shift (PSI >= 0.20)."""
    np.random.seed(42)
    ref = np.random.normal(loc=0.0, scale=1.0, size=2000)
    shifted = np.random.normal(loc=1.2, scale=1.0, size=2000)
    result = calculate_psi(ref, shifted)

    assert result["psi"] >= PSI_MODERATE_THRESHOLD
    assert result["status"] == "significant_shift"


def test_psi_moderate_shift_detection():
    """A moderately shifted distribution should fall into the moderate_shift band."""
    np.random.seed(42)
    ref = np.random.normal(loc=0.0, scale=1.0, size=5000)
    mod_shifted = np.random.normal(loc=0.35, scale=1.0, size=5000)
    result = calculate_psi(ref, mod_shifted)

    assert PSI_STABLE_THRESHOLD <= result["psi"] < 0.35
    assert result["status"] in {"moderate_shift", "significant_shift"}


def test_psi_handles_constant_distributions():
    """Constant arrays should be handled gracefully without crashing."""
    ref = np.array([5.0] * 100)
    cur = np.array([5.0] * 100)
    res_same = calculate_psi(ref, cur)
    assert res_same["psi"] == 0.0
    assert res_same["status"] == "stable"

    cur_diff = np.array([10.0] * 100)
    res_diff = calculate_psi(ref, cur_diff)
    assert res_diff["psi"] >= PSI_MODERATE_THRESHOLD
    assert res_diff["status"] == "significant_shift"


def test_psi_handles_nans_and_smoothing():
    """NaNs should be ignored and zero counts smoothed with epsilon without error."""
    ref = np.array([1.0, 2.0, 3.0, np.nan, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
    cur = np.array([1.0, 2.0, np.nan, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
    result = calculate_psi(ref, cur, num_bins=5)
    assert isinstance(result["psi"], float)
    assert result["status"] == "stable"


def test_psi_empty_input_raises_value_error():
    """Empty arrays or array of all NaNs must raise ValueError."""
    with pytest.raises(ValueError, match="Cannot calculate PSI on empty arrays"):
        calculate_psi([], [1.0, 2.0])

    with pytest.raises(ValueError, match="Cannot calculate PSI on empty arrays"):
        calculate_psi([np.nan, np.nan], [1.0, 2.0])


def test_monitor_prediction_drift_structure():
    """monitor_prediction_drift computes both PSI and location shift deltas."""
    ref_probs = np.array([0.05, 0.08, 0.12, 0.15, 0.20, 0.07, 0.04, 0.09] * 100)
    cur_probs = np.array([0.06, 0.09, 0.13, 0.16, 0.22, 0.08, 0.05, 0.10] * 100)

    drift_report = monitor_prediction_drift(ref_probs, cur_probs)

    assert drift_report["drift_type"] == "prediction_drift"
    assert "psi" in drift_report
    assert "status" in drift_report
    assert "location_shift" in drift_report
    assert drift_report["location_shift"]["mean_delta"] > 0


def test_monitor_feature_drift_across_dataframe():
    """monitor_feature_drift compares multiple numeric columns and flags shifted ones."""
    np.random.seed(42)
    ref_df = pd.DataFrame({
        "AMT_INCOME_TOTAL": np.random.normal(150000, 30000, 1000),
        "AMT_CREDIT": np.random.normal(500000, 100000, 1000),
    })
    # Stressed current dataframe: same credit, but shifted income
    cur_df = pd.DataFrame({
        "AMT_INCOME_TOTAL": np.random.normal(80000, 20000, 1000),  # Heavily shifted
        "AMT_CREDIT": np.random.normal(500000, 100000, 1000),      # Stable
    })

    report = monitor_feature_drift(ref_df, cur_df, features=["AMT_INCOME_TOTAL", "AMT_CREDIT"])

    assert report["drift_type"] == "data_drift"
    assert "AMT_INCOME_TOTAL" in report["flagged_features"]
    assert "AMT_CREDIT" not in report["flagged_features"]
    assert report["results"]["AMT_INCOME_TOTAL"]["status"] == "significant_shift"
    assert report["results"]["AMT_CREDIT"]["status"] == "stable"
