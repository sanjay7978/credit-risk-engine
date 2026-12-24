"""Draw the README's figures (docs/images/figure-*.svg, light and dark) from the committed results.

Standard library only. Run from the repository root:

    python scripts/build_readme_figures.py

Sources: frontend/src/pricing/backtest.json (test split, binned by calibrated PD),
reports/uncertainty/summary.json (reliability by decile), reports/baseline/evaluation_results.json
and reports/challenger/metrics.json (ROC-AUC).
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"
SANS = "ui-sans-serif, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"

# The workbench's own palette (frontend/src/design/tokens.css).
THEMES = {
    "light": {"bg": "#ffffff", "line": "#e3e0da", "strong": "#cdc8c0", "t1": "#101114", "t2": "#474a52", "t3": "#5c6069",
              "APPROVE": ("#0f7a47", "#0a5c35"), "MANUAL_REVIEW": ("#c7850a", "#7a5000"), "REJECT": ("#c22a4b", "#a11d3b"), "soft": 0.30},
    "dark": {"bg": "#0f1115", "line": "#21252d", "strong": "#323844", "t1": "#f5f6f8", "t2": "#b6bcc7", "t3": "#8c94a2",
             "APPROVE": ("#2fae6d", "#66d9a0"), "MANUAL_REVIEW": ("#d79c1c", "#f2c260"), "REJECT": ("#e5486b", "#ff8fa6"), "soft": 0.36},
}

# Engine output for the synthetic preset "high_risk" (Sample C): GET /presets, then POST /assess.
SAMPLE_C = {
    "raw_probability": 0.7473, "pd": 0.2326, "decision": "REJECT",
    "reasons": [("Employment length", 0.284), ("Monthly repayment", 0.241), ("Goods-to-credit ratio", 0.207)],
}


def load(path: str):
    return json.loads((ROOT / path).read_text())


def text(x, y, s, size=18, fill="", weight=400, anchor="start", font=SANS, spacing=0.0):
    return (f'<text x="{x:g}" y="{y:g}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" letter-spacing="{spacing}">{s}</text>')


def rect(x, y, w, h, fill, opacity=1.0, rx=0.0):
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{rx}" fill="{fill}" fill-opacity="{opacity}"/>'


def line(x1, y1, x2, y2, stroke, width=1.0, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{stroke}" stroke-width="{width}"{d}/>'


def svg(width, height, title, body, t):
    frame = f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="18" fill="{t["bg"]}" stroke="{t["line"]}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{title}">'
            f"<title>{title}</title>{frame}{''.join(body)}</svg>\n")


def portfolio(t):
    """Every held-out application by calibrated PD, with the ones that defaulted, and the policy bands."""
    data = load("frontend/src/pricing/backtest.json")
    meta, bins = data["meta"], data["bins"]
    step, lo, hi = meta["bin_width"], meta["thresholds"]["approve_threshold"], meta["thresholds"]["review_threshold"]
    total, shown = meta["rows"], 0.40
    left, right, top, base = 44, 1156, 112, 372
    px = (right - left) / shown
    peak = max(b[1] for b in bins)
    band = lambda pd: "APPROVE" if pd < lo - 1e-9 else "MANUAL_REVIEW" if pd < hi - 1e-9 else "REJECT"
    tally = {k: [0, 0] for k in ("APPROVE", "MANUAL_REVIEW", "REJECT")}
    out = [text(left, 48, f"{total:,} loan applications the model had never seen", 26, t["t1"], 600, spacing=-0.4),
           text(left, 78, "Each bar is 0.25 points of calibrated default probability. Solid: borrowers who did have trouble repaying.", 18, t["t2"])]
    tail = 0
    for index, n, bad, *_ in bins:
        pd = index * step
        key = band(pd)
        tally[key][0] += n
        tally[key][1] += bad
        if pd >= shown - 1e-9:
            tail += n
            continue
        x, w, k = left + pd * px, step * px - 1.4, (base - top) / peak
        out.append(rect(x, base - n * k, w, (n - bad) * k, t[key][0], t["soft"]))
        out.append(rect(x, base - bad * k, w, bad * k, t[key][0]))
    out.append(line(left, base, right, base, t["strong"], 1.5))
    for tick in (0, 0.1, 0.2, 0.3, 0.4):
        anchor = "start" if tick == 0 else "end" if tick == 0.4 else "middle"
        out.append(text(left + tick * px, base + 26, f"{tick:.0%}", 16, t["t3"], anchor=anchor, font=MONO))
    for cut in (lo, hi):
        out.append(line(left + cut * px, top - 6, left + cut * px, base + 8, t["t2"], 1.5, "5 5"))
    out.append(text(right, base - 14, f"{tail} beyond 40% not drawn", 15, t["t3"], anchor="end"))
    column = (right - left) / 3
    labels = {"APPROVE": ("Approve", "PD below 10%"), "MANUAL_REVIEW": ("Send to a person", "10% to below 20%"), "REJECT": ("Decline", "20% and above")}
    for i, (key, (n, bad)) in enumerate(tally.items()):
        x = left + i * column
        out.append(rect(x, 428, column - 28, 4, t[key][0], rx=2))
        out.append(text(x, 466, labels[key][0], 22, t[key][1], 600))
        out.append(text(x + column - 28, 466, labels[key][1], 16, t["t3"], anchor="end"))
        out.append(text(x, 522, f"{bad / n:.1%}", 46, t["t1"], 600, spacing=-1.5))
        out.append(text(x + 146, 502, "actually defaulted", 17, t["t2"]))
        out.append(text(x + 146, 523, f"{n / total:.1%} of applications", 17, t["t3"]))
    assert sum(n for n, _ in tally.values()) == total
    return svg(1200, 556, f"Distribution of {total:,} held-out applications by calibrated probability of default, with observed default rates by policy band", out, t)


def anatomy(t):
    """One synthetic applicant through the five steps."""
    s, manifest = SAMPLE_C, load("models/bundles/champion-v1.0.0/bundle_manifest.json")
    ink, red = t["t1"], t["REJECT"]
    xs = [44, 252, 460, 790, 1000]
    out = [line(44, 58, 1156, 58, t["strong"], 1.5)]
    for i, (x, name) in enumerate(zip(xs, ("PREDICT", "CALIBRATE", "EXPLAIN", "DECIDE", "RECORD"))):
        out.append(f'<circle cx="{x + 6}" cy="58" r="6" fill="{red[0] if i == 3 else ink}"/>')
        out.append(text(x, 98, name, 15, t["t3"], 600, spacing=1.4))
    out += [
        text(xs[0], 156, f'{s["raw_probability"]:.3f}', 48, ink, 600, spacing=-1.8),
        text(xs[0], 190, "raw model score", 17, t["t2"]), text(xs[0], 213, "good for ranking only", 17, t["t3"]),
        text(xs[1], 156, f'{s["pd"]:.1%}', 48, ink, 600, spacing=-1.8),
        text(xs[1], 190, "probability of default", 17, t["t2"]), text(xs[1], 213, "after Platt scaling", 17, t["t3"]),
        text(xs[3], 156, "Decline", 40, red[1], 600, spacing=-1.2),
        text(xs[3], 190, "PD is 20% or more", 17, t["t2"]), text(xs[3], 213, "versioned policy", 17, t["t3"]),
        text(xs[4], 156, "1 row", 40, ink, 600, spacing=-1.2),
        text(xs[4], 190, "append-only ledger", 17, t["t2"]), text(xs[4], 213, f'bundle {manifest["bundle_hash"][:8]}', 16, t["t3"], font=MONO),
    ]
    for i, (label, value) in enumerate(s["reasons"]):
        y = 124 + i * 34
        out.append(rect(xs[2], y, 84 * value / s["reasons"][0][1], 16, red[0], rx=3))
        out.append(text(xs[2] + 94, y + 14, label, 17, t["t2"]))
    out.append(text(xs[2], 240, "pushed the score up, by SHAP value", 16, t["t3"]))
    return svg(1200, 270, "Sample C, a synthetic applicant: raw score 0.747, calibrated probability 23.3%, three main factors, declined, recorded", out, t)


def evidence(t):
    """Left: reliability by decile. Right: ROC-AUC of the three models."""
    deciles = load("reports/uncertainty/summary.json")["validity"]["deciles"]
    base = load("reports/baseline/evaluation_results.json")["test_metrics"]
    ch = load("reports/challenger/metrics.json")
    green = t["APPROVE"]
    x0, y0, size_x, size_y, top = 92, 400, 440, 270, 0.22
    X, Y = (lambda v: x0 + v / top * size_x), (lambda v: y0 - v / top * size_y)
    out = [text(44, 48, "Are the probabilities true?", 24, t["t1"], 600, spacing=-0.4),
           text(44, 76, "Ten equal groups of test applications, with 95% intervals", 17, t["t2"])]
    for tick in (0, 0.05, 0.10, 0.15, 0.20):
        out.append(line(x0, Y(tick), x0 + size_x, Y(tick), t["line"]))
        out.append(text(x0 - 12, Y(tick) + 5, f"{tick:.0%}", 15, t["t3"], anchor="end", font=MONO))
        out.append(text(X(tick), y0 + 26, f"{tick:.0%}", 15, t["t3"], anchor="middle", font=MONO))
    out.append(line(X(0), Y(0), X(top), Y(top), t["t3"], 1.5, "5 5"))
    for d in deciles:
        out.append(line(X(d["platt"]), Y(d["ci_low"]), X(d["platt"]), Y(d["ci_high"]), green[0], 2.5))
        out.append(f'<circle cx="{X(d["platt"]):.1f}" cy="{Y(d["observed"]):.1f}" r="6" fill="{green[0]}" stroke="{t["bg"]}" stroke-width="2"/>')
    out.append(text(x0 + size_x, y0 + 52, "predicted probability", 16, t["t2"], anchor="end"))
    out.append(text(x0 + 14, Y(0.205), "observed default rate", 16, t["t2"]))
    left, width, floor = 640, 516, 0.5
    out += [line(600, 32, 600, 440, t["line"]),
            text(left, 48, "Does it rank risk?", 24, t["t1"], 600, spacing=-0.4),
            text(left, 76, "Test ROC-AUC. Bars run from 0.5 (a coin flip) to 0.8", 17, t["t2"])]
    rows = [("Logistic regression", "baseline", base["logistic_regression"]["roc_auc"], t["t3"]),
            ("Champion", "serving", base["xgboost"]["roc_auc"], t["t1"]),
            ("Challenger, no history sent", "shadow", ch["challenger_v2_history_not_provided"]["roc_auc"], green[0]),
            ("Challenger, with credit history", "shadow", ch["challenger_v2_with_history"]["roc_auc"], green[0])]
    for i, (name, role, auc, color) in enumerate(rows):
        y = 116 + i * 82
        out.append(text(left, y + 12, f'{name} <tspan fill="{t["t3"]}">· {role}</tspan>', 18, t["t1"], 500))
        out.append(rect(left, y + 26, width - 90, 14, t["line"], rx=4))
        out.append(rect(left, y + 26, (width - 90) * (auc - floor) / 0.3, 14, color, rx=4))
        out.append(text(left + width, y + 41, f"{auc:.3f}", 24, t["t1"], 600, "end"))
    return svg(1200, 470, "Reliability by decile on the test split, and test ROC-AUC of the baseline, champion and challenger", out, t)


def main() -> None:
    for name, draw in (("portfolio", portfolio), ("anatomy", anatomy), ("evidence", evidence)):
        for theme, tokens in THEMES.items():
            path = OUT / f"figure-{name}-{theme}.svg"
            path.write_text(draw(tokens))
            print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
