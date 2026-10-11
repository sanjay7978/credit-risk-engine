"""Rebuild the frozen held-out benchmark locally from the Home Credit competition data.

The benchmark (the 46,127-application test split) is row-level competition data, so it is
not committed: the Kaggle rules allow competition use only and forbid redistribution. Anyone
who has accepted the rules and downloaded the data can rebuild it byte-for-byte:

    PYTHONPATH=. python scripts/build_benchmark.py

It reads application_train.csv from data/raw/home-credit-default-risk.zip (or
data/raw/application_train.csv), takes the same split as training (src/train.make_splits,
seed 42), keeps the model inputs, the fairness-audit columns and TARGET, and checks the
result against the content fingerprint below. The gates, the monitoring reference, the
pricing backtest and the landing sculpture read it from data/evaluation/ (gitignored).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import zipfile
from pathlib import Path

import pandas as pd

from src.features import RAW_FEATURES
from src.train import make_splits

# SHA-256 of the uncompressed CSV the committed reports, gates and reference were built from.
EXPECTED_CONTENT_SHA256 = "c6de7fe3432d3bba057c0d8078131e1fe005880c6bb861dbedf727b9c3339b38"
FAIRNESS_COLUMNS = ["CODE_GENDER", "DAYS_BIRTH", "NAME_EDUCATION_TYPE", "NAME_FAMILY_STATUS", "REGION_RATING_CLIENT"]
COLUMNS = sorted({*RAW_FEATURES, *FAIRNESS_COLUMNS, "SK_ID_CURR", "TARGET"})


def load_applications(raw_dir: Path) -> pd.DataFrame:
    archive = raw_dir / "home-credit-default-risk.zip"
    if archive.is_file():
        with zipfile.ZipFile(archive) as z, z.open("application_train.csv") as handle:
            return pd.read_csv(handle)
    loose = raw_dir / "application_train.csv"
    if loose.is_file():
        return pd.read_csv(loose)
    raise FileNotFoundError(
        f"No competition data in {raw_dir}. Download it from https://www.kaggle.com/c/home-credit-default-risk/data "
        "after accepting the competition rules, and place the zip there."
    )


def build_benchmark(raw_dir: Path) -> bytes:
    _, _, test = make_splits(load_applications(raw_dir))
    buffer = io.StringIO()
    test[COLUMNS].to_csv(buffer, index=False)
    return buffer.getvalue().encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--output", default="data/evaluation/test_benchmark.csv.gz")
    args = parser.parse_args()

    content = build_benchmark(Path(args.raw_dir))
    digest = hashlib.sha256(content).hexdigest()
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as handle:
        handle.write(content)
    rows = content.count(b"\n") - 1
    status = "matches" if digest == EXPECTED_CONTENT_SHA256 else "DOES NOT MATCH"
    print(f"Wrote {out}: {rows:,} applications, content SHA-256 {digest[:12]}… ({status} the committed results)")
    if digest != EXPECTED_CONTENT_SHA256:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
