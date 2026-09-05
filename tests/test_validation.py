import pytest

from src.validation import DataValidationError, validate_application_data


def test_schema_validation_accepts_valid_input(application_frame):
    validate_application_data(application_frame)


def test_target_validation_rejects_non_binary_target(application_frame):
    application_frame.loc[0, "TARGET"] = 2
    with pytest.raises(DataValidationError, match="binary"):
        validate_application_data(application_frame)


def test_schema_validation_rejects_duplicate_identifier(application_frame):
    application_frame.loc[1, "SK_ID_CURR"] = application_frame.loc[0, "SK_ID_CURR"]
    with pytest.raises(DataValidationError, match="unique"):
        validate_application_data(application_frame)
