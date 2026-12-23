"""Regenerate frontend/src/lib/fixtures.js from real engine output.

The landing page, the /demo waiting state and the styleguide show saved engine results, labelled
as examples. This runs the decision engine on the synthetic presets in frontend/src/presets.js and
writes what it returns, so the numbers and the policy version always come from the engine. Never
edit the fixture by hand: run this again when the champion bundle or the policy changes.

Needs Node (to read presets.js) and the engine's Python packages.

    PYTHONPATH=. python scripts/capture_engine_fixtures.py
"""

from __future__ import annotations

import json
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

from src.counterfactual import find_counterfactual
from src.predict import assess_applicant

ROOT = Path(__file__).resolve().parents[1]
PRESETS = ROOT / "frontend" / "src" / "presets.js"
OUTPUT = ROOT / "frontend" / "src" / "lib" / "fixtures.js"

HEADER = """/**
 * Engine fixtures, captured on {day} from the local decision engine
 * ({bundle}, {policy}) by scripts/capture_engine_fixtures.py, which runs
 * assess_applicant() and find_counterfactual() on the three synthetic presets in src/presets.js.
 * These are real engine outputs. They are used only as labelled examples (styleguide, landing
 * page, the /demo waiting state) and must never be shown as live data. Do not edit by hand:
 * run the script again.
 */
export const ENGINE_FIXTURES = """


def load_presets() -> dict[str, dict[str, Any]]:
    """The presets' applicant data, read by running the JS module itself."""
    code = f"import({json.dumps(PRESETS.as_uri())}).then((m) => console.log(JSON.stringify(m.DEFAULT_PRESETS)))"
    out = subprocess.run(["node", "--input-type=module", "-e", code], check=True, capture_output=True, text=True).stdout
    return {key: preset["data"] for key, preset in json.loads(out).items()}


def main() -> None:
    presets = load_presets()
    fixtures: dict[str, Any] = {key: assess_applicant(data) for key, data in presets.items()}
    fixtures["medium_risk_counterfactual"] = find_counterfactual(presets["medium_risk"])
    sample = fixtures["high_risk"]
    header = HEADER.format(day=date.today().isoformat(), bundle=sample["bundle_id"], policy=sample["policy"]["policy_version"])
    OUTPUT.write_text(header + json.dumps(fixtures, indent=2) + ";\n", encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
