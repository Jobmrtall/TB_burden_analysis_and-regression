"""Build the interactive TB burden dashboard (docs/index.html).

Run from the repository root after the pipeline and notebooks:

    python src/tb_pipeline.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb
    python src/build_dashboard.py

The page is a single static HTML file with the data embedded as JSON and
Plotly.js loaded from a CDN, so GitHub Pages can serve it from /docs.
Every number on the page comes from data/processed/ or from the model
tables the notebooks write to outputs/tables/ (trend model, TB/HIV
correlation by year), so the dashboard changes only when the pipeline or
notebook outputs change, and those changes show up in git history.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

from style import REGION_COLORS, REGION_ORDER
from tb_pipeline import REGION_NAMES

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
TABLES = ROOT / "outputs" / "tables"
OUT = ROOT / "docs" / "index.html"
TEMPLATE = Path(__file__).with_name("dashboard_template.html")


def columnar(df: pd.DataFrame) -> dict:
    """Compact column-oriented JSON (much smaller than row records)."""
    out = {}
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_float_dtype(s):
            out[col] = [None if pd.isna(v) else round(float(v), 2) for v in s]
        elif pd.api.types.is_integer_dtype(s):
            out[col] = [int(v) for v in s]
        else:
            out[col] = [None if pd.isna(v) else str(v) for v in s]
    return out


def main() -> None:
    tb = pd.read_csv(PROCESSED / "tb_clean.csv")
    ry = pd.read_csv(PROCESSED / "tb_region_year.csv")

    keep = ["iso3", "country", "region", "year", "pop",
            "prev_100k", "prev_100k_lo", "prev_100k_hi",
            "inc_100k", "inc_100k_lo", "inc_100k_hi",
            "mort_100k", "mort_100k_lo", "mort_100k_hi",
            "deaths_n", "inc_n", "hiv_pct_inc", "cdr_pct"]
    payload = {
        "countries": columnar(tb[keep]),
        "regions": columnar(ry[["region", "region_name", "year", "prev_100k", "inc_100k", "mort_100k",
                                "cfr_pct", "cdr_pct", "pop", "n_countries"]]),
        "feTrend": columnar(pd.read_csv(TABLES / "fe_trend_annual_pct_change.csv")),
        "hivRho": columnar(pd.read_csv(TABLES / "hiv_rho_by_year.csv").round(3)),
        "regionNames": {**REGION_NAMES, "WLD": "World"},
        "regionOrder": REGION_ORDER,
        "regionColors": REGION_COLORS,
        "built": date.today().isoformat(),
        "nRows": int(len(tb)),
        "nCountries": int(tb.iso3.nunique()),
    }

    html = TEMPLATE.read_text(encoding="utf-8").replace(
        "/*__DATA__*/null", json.dumps(payload, separators=(",", ":"))
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
