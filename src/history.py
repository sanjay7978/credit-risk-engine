"""Credit-history features: an applicant's record before this application.

Aggregates Home Credit's history tables (credit bureau, previous applications, installment
payments, POS and credit-card balances) into 15 interpretable summary fields, one row per
applicant. At serving time a lender's system would send the same summary with the
application (what a bureau report gives you); every field is optional.

Time safety: every source record is dated relative to the current application (DAYS_* and
MONTHS_BALANCE are <= 0), and only records strictly before it are used.

Missing data has two meanings that are kept apart:
- no records in a table (history checked, nothing there): counts are 0 and rates are NaN;
- no history provided at all: every field is NaN.

The raw tables stay in data/raw (gitignored); only aggregates leave this module.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

CHUNK_ROWS = 2_000_000
DEFAULT_ZIP = Path("data/raw/home-credit-default-risk.zip")
DEFAULT_CACHE = Path("data/processed/history_features.csv.gz")


@dataclass(frozen=True)
class HistoryFeature:
    name: str
    label: str
    definition: str
    # Expected direction of default risk as the value rises: +1 riskier, -1 safer, 0 none assumed.
    # Only +1/-1 features get a monotonic constraint, and only where the direction is domain-sound.
    direction: int
    lower: float | None = 0.0
    upper: float | None = None


HISTORY_FEATURES: list[HistoryFeature] = [
    HistoryFeature("bureau_loans", "Credit bureau loans", "Number of loans the credit bureau reports (any status).", 0),
    HistoryFeature("bureau_active_loans", "Active bureau loans", "Number of bureau loans still active.", 0),
    HistoryFeature("bureau_debt_to_credit", "Bureau debt to credit", "Outstanding debt on active bureau loans divided by their total credit.", 1, 0.0, 10.0),
    HistoryFeature("bureau_max_days_overdue", "Worst days overdue (bureau)", "Most days currently overdue on any bureau loan.", 1),
    HistoryFeature("bureau_overdue_amount", "Overdue amount (bureau)", "Total amount currently overdue on bureau loans.", 1),
    HistoryFeature("bureau_years_since_last_credit", "Years since last bureau credit", "Years since the most recent bureau loan was opened.", 0, 0.0, 30.0),
    HistoryFeature("prev_applications", "Previous applications", "Number of earlier applications with this lender.", 0),
    HistoryFeature("prev_refused_share", "Share of previous applications refused", "Refused earlier applications divided by all earlier applications.", 1, 0.0, 1.0),
    HistoryFeature("prev_years_since_last_decision", "Years since last application decision", "Years since the most recent earlier application was decided.", 0, 0.0, 30.0),
    HistoryFeature("inst_late_share", "Share of installments paid late", "Payments made after their due date divided by all installment payments.", 1, 0.0, 1.0),
    HistoryFeature("inst_mean_days_late", "Average days late", "Average days past the due date across installment payments (on-time counts as 0).", 1),
    HistoryFeature("inst_underpaid_share", "Share of installments underpaid", "Payments smaller than the installment due divided by all installment payments.", 1, 0.0, 1.0),
    HistoryFeature("pos_max_days_past_due", "Worst days past due (POS loans)", "Most days past due in any month on point-of-sale or cash loans.", 1),
    HistoryFeature("cc_mean_utilisation", "Average card utilisation", "Average monthly card balance divided by the card's credit limit.", 1, 0.0, 10.0),
    HistoryFeature("cc_max_days_past_due", "Worst days past due (cards)", "Most days past due in any month on a credit card.", 1),
]
HISTORY_COLUMNS = [f.name for f in HISTORY_FEATURES]
HISTORY_BY_NAME = {f.name: f for f in HISTORY_FEATURES}
# Counts are 0 when a table has no records for an applicant; rates and extremes stay NaN.
COUNT_COLUMNS = ["bureau_loans", "bureau_active_loans", "prev_applications"]


def _chunks(archive: zipfile.ZipFile, name: str, usecols: list[str]):
    with archive.open(name) as handle:
        yield from pd.read_csv(handle, usecols=usecols, chunksize=CHUNK_ROWS)


def _bureau(archive: zipfile.ZipFile) -> pd.DataFrame:
    cols = ["SK_ID_CURR", "CREDIT_ACTIVE", "DAYS_CREDIT", "CREDIT_DAY_OVERDUE", "AMT_CREDIT_SUM", "AMT_CREDIT_SUM_DEBT", "AMT_CREDIT_SUM_OVERDUE"]
    parts = []
    for c in _chunks(archive, "bureau.csv", cols):
        c = c[c["DAYS_CREDIT"] < 0]
        active = c["CREDIT_ACTIVE"].eq("Active")
        parts.append(pd.DataFrame({
            "SK_ID_CURR": c["SK_ID_CURR"],
            "loans": 1,
            "active": active.astype(int),
            "active_debt": c["AMT_CREDIT_SUM_DEBT"].clip(lower=0).where(active, 0).fillna(0),
            "active_credit": c["AMT_CREDIT_SUM"].where(active, 0).fillna(0),
            "overdue_days": c["CREDIT_DAY_OVERDUE"],
            "overdue_amount": c["AMT_CREDIT_SUM_OVERDUE"].fillna(0),
            "days_credit": c["DAYS_CREDIT"],
        }).groupby("SK_ID_CURR").agg(
            loans=("loans", "sum"), active=("active", "sum"), active_debt=("active_debt", "sum"),
            active_credit=("active_credit", "sum"), overdue_days=("overdue_days", "max"),
            overdue_amount=("overdue_amount", "sum"), days_credit=("days_credit", "max"),
        ))
    g = pd.concat(parts).groupby(level=0).agg(
        loans=("loans", "sum"), active=("active", "sum"), active_debt=("active_debt", "sum"),
        active_credit=("active_credit", "sum"), overdue_days=("overdue_days", "max"),
        overdue_amount=("overdue_amount", "sum"), days_credit=("days_credit", "max"),
    )
    return pd.DataFrame({
        "bureau_loans": g["loans"],
        "bureau_active_loans": g["active"],
        "bureau_debt_to_credit": (g["active_debt"] / g["active_credit"].where(g["active_credit"] > 0)).clip(upper=10),
        "bureau_max_days_overdue": g["overdue_days"],
        "bureau_overdue_amount": g["overdue_amount"],
        "bureau_years_since_last_credit": -g["days_credit"] / 365.25,
    })


def _previous(archive: zipfile.ZipFile) -> pd.DataFrame:
    cols = ["SK_ID_CURR", "NAME_CONTRACT_STATUS", "DAYS_DECISION"]
    parts = []
    for c in _chunks(archive, "previous_application.csv", cols):
        c = c[c["DAYS_DECISION"] < 0]
        parts.append(pd.DataFrame({
            "SK_ID_CURR": c["SK_ID_CURR"], "n": 1, "refused": c["NAME_CONTRACT_STATUS"].eq("Refused").astype(int), "days": c["DAYS_DECISION"],
        }).groupby("SK_ID_CURR").agg(n=("n", "sum"), refused=("refused", "sum"), days=("days", "max")))
    g = pd.concat(parts).groupby(level=0).agg(n=("n", "sum"), refused=("refused", "sum"), days=("days", "max"))
    return pd.DataFrame({
        "prev_applications": g["n"],
        "prev_refused_share": g["refused"] / g["n"],
        "prev_years_since_last_decision": -g["days"] / 365.25,
    })


def _installments(archive: zipfile.ZipFile) -> pd.DataFrame:
    cols = ["SK_ID_CURR", "DAYS_INSTALMENT", "DAYS_ENTRY_PAYMENT", "AMT_INSTALMENT", "AMT_PAYMENT"]
    parts = []
    for c in _chunks(archive, "installments_payments.csv", cols):
        c = c[(c["DAYS_INSTALMENT"] < 0) & c["DAYS_ENTRY_PAYMENT"].notna() & (c["DAYS_ENTRY_PAYMENT"] < 0)]
        days_late = (c["DAYS_ENTRY_PAYMENT"] - c["DAYS_INSTALMENT"]).clip(lower=0)
        parts.append(pd.DataFrame({
            "SK_ID_CURR": c["SK_ID_CURR"], "n": 1, "late": (days_late > 0).astype(int), "days_late": days_late,
            "under": (c["AMT_PAYMENT"] < c["AMT_INSTALMENT"] - 1.0).astype(int),
        }).groupby("SK_ID_CURR").sum())
    g = pd.concat(parts).groupby(level=0).sum()
    return pd.DataFrame({
        "inst_late_share": g["late"] / g["n"],
        "inst_mean_days_late": g["days_late"] / g["n"],
        "inst_underpaid_share": g["under"] / g["n"],
    })


def _pos(archive: zipfile.ZipFile) -> pd.DataFrame:
    parts = []
    for c in _chunks(archive, "POS_CASH_balance.csv", ["SK_ID_CURR", "MONTHS_BALANCE", "SK_DPD"]):
        c = c[c["MONTHS_BALANCE"] < 0]
        parts.append(c.groupby("SK_ID_CURR")["SK_DPD"].max())
    return pd.DataFrame({"pos_max_days_past_due": pd.concat(parts).groupby(level=0).max()})


def _cards(archive: zipfile.ZipFile) -> pd.DataFrame:
    cols = ["SK_ID_CURR", "MONTHS_BALANCE", "AMT_BALANCE", "AMT_CREDIT_LIMIT_ACTUAL", "SK_DPD"]
    parts = []
    for c in _chunks(archive, "credit_card_balance.csv", cols):
        c = c[c["MONTHS_BALANCE"] < 0]
        util = (c["AMT_BALANCE"].clip(lower=0) / c["AMT_CREDIT_LIMIT_ACTUAL"].where(c["AMT_CREDIT_LIMIT_ACTUAL"] > 0)).clip(upper=10)
        parts.append(pd.DataFrame({"SK_ID_CURR": c["SK_ID_CURR"], "util_sum": util.fillna(0), "util_n": util.notna().astype(int), "dpd": c["SK_DPD"]})
                     .groupby("SK_ID_CURR").agg(util_sum=("util_sum", "sum"), util_n=("util_n", "sum"), dpd=("dpd", "max")))
    g = pd.concat(parts).groupby(level=0).agg(util_sum=("util_sum", "sum"), util_n=("util_n", "sum"), dpd=("dpd", "max"))
    return pd.DataFrame({"cc_mean_utilisation": g["util_sum"] / g["util_n"].where(g["util_n"] > 0), "cc_max_days_past_due": g["dpd"]})


def build_history_table(zip_path: str | Path = DEFAULT_ZIP) -> pd.DataFrame:
    """One row of HISTORY_COLUMNS per SK_ID_CURR that appears in any history table."""
    with zipfile.ZipFile(zip_path) as archive:
        frames = [_bureau(archive), _previous(archive), _installments(archive), _pos(archive), _cards(archive)]
    table = pd.concat(frames, axis=1)
    table.index.name = "SK_ID_CURR"
    return table.reindex(columns=HISTORY_COLUMNS).astype(float)


def load_history_table(zip_path: str | Path = DEFAULT_ZIP, cache: str | Path = DEFAULT_CACHE, rebuild: bool = False) -> pd.DataFrame:
    """The history table, built once from the zip and cached as compressed CSV (gitignored)."""
    cache = Path(cache)
    if cache.is_file() and not rebuild:
        return pd.read_csv(cache, index_col="SK_ID_CURR")
    table = build_history_table(zip_path)
    cache.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(cache)
    return table


def attach_history(applications: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """Applications with their history columns: counts 0 when a table has no records."""
    joined = applications.join(table, on="SK_ID_CURR")
    for column in COUNT_COLUMNS:
        joined[column] = joined[column].fillna(0.0)
    return joined


def history_provided(data: pd.DataFrame) -> pd.Series:
    """True for rows that carry any history field."""
    present = [c for c in HISTORY_COLUMNS if c in data.columns]
    if not present:
        return pd.Series(False, index=data.index)
    return data[present].notna().any(axis=1)


def history_frame(data: pd.DataFrame) -> pd.DataFrame:
    """The history columns of `data`, NaN where absent (not provided)."""
    out = pd.DataFrame(index=data.index)
    for column in HISTORY_COLUMNS:
        out[column] = pd.to_numeric(data[column], errors="coerce") if column in data.columns else np.nan
    return out
