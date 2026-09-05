import numpy as np

from src.calibration import PlattCalibrator


def test_platt_calibration_outputs_probabilities_between_zero_and_one():
    raw_probabilities = np.array([0.05, 0.15, 0.25, 0.65, 0.85, 0.95])
    y_true = np.array([0, 0, 0, 1, 1, 1])

    calibrator = PlattCalibrator.fit(raw_probabilities, y_true)
    calibrated = calibrator.predict_proba(raw_probabilities)

    assert calibrated.shape == raw_probabilities.shape
    assert np.all(calibrated >= 0)
    assert np.all(calibrated <= 1)
