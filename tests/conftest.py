import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

# Point every database test at a separate "<name>_test" database before anything imports
# backend.database, so test runs never write to the development audit ledger. Set
# TEST_DATABASE_URL to override the derived URL.
_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT / ".env")
_DEV_URL = make_url(os.getenv("DATABASE_URL", "postgresql+psycopg://credit_risk_user:credit_risk_password@localhost:5432/credit_risk"))
_TEST_URL = make_url(os.getenv("TEST_DATABASE_URL") or _DEV_URL.set(database=f"{_DEV_URL.database}_test"))
if _TEST_URL.database == _DEV_URL.database and _TEST_URL.host == _DEV_URL.host and _TEST_URL.port == _DEV_URL.port:
    raise RuntimeError("TEST_DATABASE_URL must not point at the development database.")
os.environ.setdefault("LOG_FORMAT", "plain")
os.environ["DATABASE_URL"] = _TEST_URL.render_as_string(hide_password=False)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from src.features import RAW_FEATURES  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _isolated_test_database():
    """Create the test database if needed, migrate it to head, and start from empty tables.

    If PostgreSQL is unreachable this does nothing, so tests that need no database still run.
    """
    try:
        admin = create_engine(_TEST_URL.set(database="postgres"), isolation_level="AUTOCOMMIT")
        with admin.connect() as connection:
            exists = connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": _TEST_URL.database})
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{_TEST_URL.database}"'))
        admin.dispose()
    except Exception:
        yield
        return

    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(_ROOT / "alembic.ini")), "head")

    from backend.database import engine

    with engine.begin() as connection:
        tables = connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'")
        ).all()
        if tables:
            connection.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def purge_audit_rows():
    """Remove audit rows a test inserted. The ledger is append-only (a trigger rejects DELETE), so
    test cleanup, and only test cleanup, disables the trigger inside one transaction."""

    def purge(assessment_ids) -> None:
        from backend.database import engine

        ids = list(assessment_ids)
        if not ids:
            return
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessment_audit DISABLE TRIGGER trg_assessment_audit_immutable"))
            connection.execute(text("DELETE FROM assessment_audit WHERE assessment_id = ANY(:ids)"), {"ids": ids})
            connection.execute(text("ALTER TABLE assessment_audit ENABLE TRIGGER trg_assessment_audit_immutable"))

    return purge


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


@pytest.fixture(autouse=True)
def _fresh_rate_limits(monkeypatch):
    """Every test starts with empty rate-limit buckets and default limits."""
    from backend.ratelimit import LIMITER

    for name in ("RATE_LIMIT_WRITE", "RATE_LIMIT_HEAVY", "RATE_LIMIT_LIGHT", "RATE_LIMIT_ENABLED", "CLIENT_IP_HEADER", "BATCH_MAX_APPLICANTS"):
        monkeypatch.delenv(name, raising=False)
    LIMITER.reset()
    yield
    LIMITER.reset()
