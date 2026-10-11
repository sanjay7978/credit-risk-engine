"""Synthetic applications for tests: invented values, never rows from the Home Credit data.

The real held-out benchmark is built locally from the competition download
(scripts/build_benchmark.py) and is not committed, so tests that need many applications
use this generator instead. It covers every model input plus the demographic columns the
fairness audit groups by, with a TARGET drawn at roughly the dataset's default rate.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

PRESETS = json.loads((Path(__file__).resolve().parent.parent / "backend" / "presets.json").read_text())

OCCUPATIONS = ["Laborers", "Sales staff", "Core staff", "Drivers", "Managers", "Accountants"]
ORGANIZATIONS = ["Business Entity Type 3", "Self-employed", "School", "Trade: type 7", "Government", "Medicine"]
INCOME_TYPES = ["Working", "Commercial associate", "State servant", "Pensioner"]


def synthetic_applications(rows: int = 200, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    base = PRESETS["medium_risk"]
    income = rng.choice([90_000, 112_500, 135_000, 180_000, 225_000, 270_000, 360_000], rows).astype(float)
    credit = np.round(income * rng.uniform(1.0, 5.0, rows), -3)
    data = {key: [value] * rows for key, value in base.items()}
    data.update({
        "SK_ID_CURR": np.arange(900_100, 900_100 + rows),
        "AMT_INCOME_TOTAL": income,
        "AMT_CREDIT": credit,
        "AMT_ANNUITY": np.round(credit * rng.uniform(0.035, 0.07, rows), -1),
        "AMT_GOODS_PRICE": np.round(credit * rng.uniform(0.8, 1.0, rows), -3),
        "NAME_INCOME_TYPE": rng.choice(INCOME_TYPES, rows),
        "OCCUPATION_TYPE": rng.choice(OCCUPATIONS, rows),
        "ORGANIZATION_TYPE": rng.choice(ORGANIZATIONS, rows),
        "DAYS_EMPLOYED": -rng.integers(30, 6000, rows),
        "CNT_CHILDREN": rng.choice([0, 0, 1, 2], rows),
        "DAYS_LAST_PHONE_CHANGE": -rng.integers(0, 2500, rows).astype(float),
        "AMT_REQ_CREDIT_BUREAU_YEAR": rng.choice([0, 1, 2, 3, 5], rows),
        "FLAG_OWN_REALTY": rng.choice(["Y", "N"], rows),
        "HOUR_APPR_PROCESS_START": rng.integers(8, 19, rows),
        # Demographics: used only by the fairness audit, never by the model.
        "CODE_GENDER": rng.choice(["F", "M"], rows),
        "DAYS_BIRTH": -rng.integers(21 * 365, 68 * 365, rows),
        "NAME_EDUCATION_TYPE": rng.choice(["Secondary / secondary special", "Higher education", "Incomplete higher"], rows),
        "NAME_FAMILY_STATUS": rng.choice(["Married", "Single / not married", "Civil marriage"], rows),
        "REGION_RATING_CLIENT": rng.choice([1, 2, 3], rows),
        "TARGET": (rng.random(rows) < 0.08).astype(int),
    })
    frame = pd.DataFrame(data)
    frame.loc[frame["NAME_INCOME_TYPE"] == "Pensioner", "DAYS_EMPLOYED"] = 365243
    frame["CNT_FAM_MEMBERS"] = frame["CNT_CHILDREN"] + rng.choice([1, 2], rows)
    if rows >= 2:
        frame.loc[frame.index[:2], "TARGET"] = [0, 1]  # both classes, whatever the seed
    return frame
