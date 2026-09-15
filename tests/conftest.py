import numpy as np
import pandas as pd
import pytest

from src.features import RAW_FEATURES


@pytest.fixture
def application_frame() -> pd.DataFrame:
    rows = 30
    data = {}
    categorical = {
        "NAME_CONTRACT_TYPE": "Cash loans", "NAME_INCOME_TYPE": "Working",
        "OCCUPATION_TYPE": "Laborers", "ORGANIZATION_TYPE": "Business Entity Type 3",
        "FLAG_OWN_CAR": "N", "FLAG_OWN_REALTY": "Y", "NAME_HOUSING_TYPE": "House / apartment",
        "NAME_TYPE_SUITE": "Unaccompanied", "WEEKDAY_APPR_PROCESS_START": "MONDAY",
    }
    for column in RAW_FEATURES:
        if column in categorical:
            data[column] = [categorical[column]] * rows
        elif column.startswith("FLAG_DOCUMENT_") or column.startswith("FLAG_"):
            data[column] = [index % 2 for index in range(rows)]
        elif column.startswith("AMT_REQ_CREDIT_BUREAU_"):
            data[column] = [index % 3 for index in range(rows)]
        elif column == "DAYS_EMPLOYED":
            data[column] = [365243 if index == 0 else -365 * (index + 1) for index in range(rows)]
        elif column == "DAYS_LAST_PHONE_CHANGE":
            data[column] = [-index for index in range(rows)]
        elif column == "HOUR_APPR_PROCESS_START":
            data[column] = [index % 24 for index in range(rows)]
        elif column == "AMT_INCOME_TOTAL":
            data[column] = [100000 + 1000 * index for index in range(rows)]
        elif column == "AMT_CREDIT":
            data[column] = [200000 + 1000 * index for index in range(rows)]
        elif column == "AMT_ANNUITY":
            data[column] = [20000 + 100 * index for index in range(rows)]
        elif column == "AMT_GOODS_PRICE":
            data[column] = [180000 + 1000 * index for index in range(rows)]
        elif column == "REGION_POPULATION_RELATIVE":
            data[column] = [0.02] * rows
        elif column == "OWN_CAR_AGE":
            data[column] = [np.nan if index % 2 else 5 for index in range(rows)]
        elif column == "CNT_FAM_MEMBERS":
            data[column] = [2] * rows
        else:
            data[column] = [index % 3 for index in range(rows)]
    data["SK_ID_CURR"] = list(range(100000, 100000 + rows))
    data["TARGET"] = [index % 2 for index in range(rows)]
    return pd.DataFrame(data)


@pytest.fixture
def sample_applicant_row(application_frame: pd.DataFrame) -> pd.DataFrame:
    return application_frame.iloc[0:1].copy()
