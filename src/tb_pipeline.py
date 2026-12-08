"""Reproducible cleaning pipeline for the WHO TB burden dataset (1990-2013).

Run from the repository root:

    python src/tb_pipeline.py

Inputs : data/raw/TB_Burden_Country_Dataset.xlsx (unchanged WHO file)
Outputs: data/processed/tb_clean.csv
         data/processed/tb_region_year.csv
         outputs/tables/missingness.csv

Design decisions (see README for the reasoning):
* No clipping or winsorising. These are modelled WHO estimates, not
  measurement errors. High values belong to high-burden countries.
  Instead, potential outliers are *flagged* with the 1.5 x IQR rule so they
  can be reviewed or excluded in a sensitivity analysis.
* No imputation of the WHO estimates. Missing HIV and case-detection values
  mean that WHO did not publish an estimate for that country-year.
  Filling them with a regional median would invent data. Each analysis uses
  the rows where its own variables are available, and says so.
* Regional rates are population-weighted (total cases / total population),
  not an unweighted mean of country rates. The unweighted mean would give
  Tuvalu the same weight as India.
* Regional case fatality and case detection are case-weighted in the same
  way: total deaths (or notifications) / total estimated incident cases.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "TB_Burden_Country_Dataset.xlsx"
PROCESSED = ROOT / "data" / "processed"
TABLES = ROOT / "outputs" / "tables"

REGION_NAMES = {
    "AFR": "Africa",
    "AMR": "Americas",
    "EMR": "Eastern Mediterranean",
    "EUR": "Europe",
    "SEA": "South-East Asia",
    "WPR": "Western Pacific",
}

# Original WHO column -> short analysis name
RENAME = {
    "Country or territory name": "country",
    "ISO 3-character country/territory code": "iso3",
    "Region": "region",
    "Year": "year",
    "Estimated total population number": "pop",
    # prevalence
    "Estimated prevalence of TB (all forms) per 100 000 population": "prev_100k",
    "Estimated prevalence of TB (all forms) per 100 000 population, low bound": "prev_100k_lo",
    "Estimated prevalence of TB (all forms) per 100 000 population, high bound": "prev_100k_hi",
    "Estimated prevalence of TB (all forms)": "prev_n",
    # incidence
    "Estimated incidence (all forms) per 100 000 population": "inc_100k",
    "Estimated incidence (all forms) per 100 000 population, low bound": "inc_100k_lo",
    "Estimated incidence (all forms) per 100 000 population, high bound": "inc_100k_hi",
    "Estimated number of incident cases (all forms)": "inc_n",
    # mortality (excluding HIV)
    "Estimated mortality of TB cases (all forms, excluding HIV) per 100 000 population": "mort_100k",
    "Estimated mortality of TB cases (all forms, excluding HIV), per 100 000 population, low bound": "mort_100k_lo",
    "Estimated mortality of TB cases (all forms, excluding HIV), per 100 000 population, high bound": "mort_100k_hi",
    "Estimated number of deaths from TB (all forms, excluding HIV)": "deaths_n",
    # TB/HIV and case detection
    "Estimated HIV in incident TB (percent)": "hiv_pct_inc",
    "Estimated mortality of TB cases who are HIV-positive, per 100 000 population": "hiv_mort_100k",
    "Case detection rate (all forms), percent": "cdr_pct",
}

RATE_COLS = ["prev_100k", "inc_100k", "mort_100k"]

# Two country names in the WHO file were saved with a broken character encoding
# (for example "C么te d'Ivoire"). Fix them so labels and joins with other data work.
NAME_FIXES = {"C\u4e48te d'Ivoire": "C\u00f4te d'Ivoire", "Cura\u83bdao": "Cura\u00e7ao"}


def load_raw(path: Path = RAW) -> pd.DataFrame:
    """Read the unchanged WHO workbook."""
    return pd.read_excel(path)


def missingness(raw: pd.DataFrame) -> pd.DataFrame:
    """Share of missing values per original column, highest first."""
    out = (
        raw.isna()
        .mean()
        .mul(100)
        .round(1)
        .rename("pct_missing")
        .rename_axis("column")
        .reset_index()
        .sort_values("pct_missing", ascending=False)
    )
    return out


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    """Rename, type-check and flag the dataset. Returns one row per country-year."""
    missing_cols = set(RENAME) - set(raw.columns)
    if missing_cols:
        raise KeyError(f"Expected WHO columns not found: {sorted(missing_cols)}")

    df = raw[list(RENAME)].rename(columns=RENAME).copy()
    df["country"] = df["country"].replace(NAME_FIXES)
    garbled = [c for c in df["country"].unique() if any(ord(ch) > 0x2FF for ch in c)]
    if garbled:
        raise ValueError(f"Country names with unexpected characters: {garbled}")
    df["year"] = df["year"].astype(int)
    df["region_name"] = df["region"].map(REGION_NAMES)

    # Integrity checks: fail loudly instead of silently producing wrong numbers
    dupes = df.duplicated(["iso3", "year"]).sum()
    if dupes:
        raise ValueError(f"{dupes} duplicated country-year rows")
    if df["region_name"].isna().any():
        raise ValueError(f"Unknown region codes: {df.loc[df.region_name.isna(), 'region'].unique()}")
    for col in RATE_COLS:
        bad = (df[col] < df[f"{col}_lo"]) | (df[col] > df[f"{col}_hi"])
        if bad.any():
            raise ValueError(f"{col}: {bad.sum()} point estimates outside their uncertainty bounds")
        if (df[col] < 0).any():
            raise ValueError(f"{col}: negative rates")

    # Flag (do not clip) values outside 1.5 x IQR, computed within each year
    for col in RATE_COLS:
        q1 = df.groupby("year")[col].transform(lambda s: s.quantile(0.25))
        q3 = df.groupby("year")[col].transform(lambda s: s.quantile(0.75))
        iqr = q3 - q1
        df[f"outlier_iqr_{col}"] = (df[col] < q1 - 1.5 * iqr) | (df[col] > q3 + 1.5 * iqr)

    # Log rates (+1 because a few small countries report 0) for skewed-data models
    for col in RATE_COLS:
        df[f"log_{col}"] = np.log1p(df[col])

    # Implied average duration of prevalent disease (years) = prevalence / incidence
    # (undefined where incidence is 0, so set to NaN instead of infinity)
    df["implied_duration_yrs"] = (df["prev_100k"] / df["inc_100k"]).replace([np.inf, -np.inf], np.nan)

    # Case fatality ratio proxy: TB deaths among HIV-negative people per incident case (%).
    # The numerator excludes HIV-positive deaths, but the denominator includes HIV-positive
    # cases, so this understates total fatality where HIV is common.
    df["cfr_pct"] = (df["mort_100k"] / df["inc_100k"] * 100).replace([np.inf, -np.inf], np.nan)
    # Notified cases implied by the case detection rate (CDR = notifications / estimated incidence)
    df["notified_n"] = df["cdr_pct"] / 100 * df["inc_n"]

    return df.sort_values(["region", "country", "year"]).reset_index(drop=True)


def region_year_rates(df: pd.DataFrame) -> pd.DataFrame:
    """Population-weighted rates per 100k by WHO region and year, plus a global row."""

    def weighted(g: pd.DataFrame) -> pd.Series:
        out = {}
        for rate, count in [("prev_100k", "prev_n"), ("inc_100k", "inc_n"), ("mort_100k", "deaths_n")]:
            ok = g[count].notna()
            out[rate] = g.loc[ok, count].sum() / g.loc[ok, "pop"].sum() * 1e5
        ok = g["inc_n"].notna()
        out["cfr_pct"] = g.loc[ok, "deaths_n"].sum() / g.loc[ok, "inc_n"].sum() * 100
        ok = g["notified_n"].notna()
        out["cdr_pct"] = g.loc[ok, "notified_n"].sum() / g.loc[ok, "inc_n"].sum() * 100 if ok.any() else np.nan
        out["inc_n"] = g["inc_n"].sum()
        out["deaths_n"] = g["deaths_n"].sum()
        out["pop"] = g["pop"].sum()
        out["n_countries"] = g["iso3"].nunique()
        return pd.Series(out)

    by_region = (
        df.groupby(["region", "region_name", "year"])
        .apply(weighted, include_groups=False)
        .reset_index()
    )
    world = df.groupby("year").apply(weighted, include_groups=False).reset_index()
    world["region"], world["region_name"] = "WLD", "World"
    return pd.concat([by_region, world], ignore_index=True).round(2)


def main() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)

    raw = load_raw()
    missingness(raw).to_csv(TABLES / "missingness.csv", index=False)

    df = clean(raw)
    df.to_csv(PROCESSED / "tb_clean.csv", index=False)

    ry = region_year_rates(df)
    ry.to_csv(PROCESSED / "tb_region_year.csv", index=False)

    print(f"Rows: {len(df):,} | countries: {df.iso3.nunique()} | years: {df.year.min()}-{df.year.max()}")
    print("Flagged (not removed) as IQR outliers:")
    for col in RATE_COLS:
        print(f"  {col}: {df[f'outlier_iqr_{col}'].sum()} country-years")
    print(f"Wrote {PROCESSED / 'tb_clean.csv'} and {PROCESSED / 'tb_region_year.csv'}")


if __name__ == "__main__":
    main()
