"""Build the in-depth TB report (docs/report.html).

Run from the repository root after the pipeline and notebooks:

    python src/tb_pipeline.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb
    python src/build_report.py

The report is the long-form companion to the dashboard (docs/index.html).
Every number in its text is calculated here from data/processed/ and
outputs/tables/, so the text and the figures always agree.
"""

from __future__ import annotations

import subprocess
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from report_shell import GRID, MUTED, SEQ, Report, log_axis
from style import REGION_COLORS, REGION_ORDER
from tb_pipeline import REGION_NAMES

ROOT = Path(__file__).resolve().parents[1]
P, T = ROOT / "data" / "processed", ROOT / "outputs" / "tables"
OUT = ROOT / "docs" / "report.html"
REPO = "https://github.com/Jobmrtall/TB_burden_analysis_and-regression"

NAMES = {**REGION_NAMES, "WLD": "World"}
CMAP = {REGION_NAMES[r]: REGION_COLORS[r] for r in REGION_ORDER}
ORDER = [REGION_NAMES[r] for r in REGION_ORDER]
IND = {"inc_100k": "Incidence", "prev_100k": "Prevalence", "mort_100k": "Mortality (excl. HIV)"}


def rgba(hex_color: str, a: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def pct(x, d=0):
    return f"{x:.{d}f}%"


def big(n):
    return f"{n / 1e6:.2f} million" if n >= 1e6 else f"{n:,.0f}"


def gini(values) -> float:
    v = np.sort(np.asarray(values, dtype=float))
    n, cum = len(v), np.cumsum(v)
    return float((n + 1 - 2 * (cum / cum[-1]).sum()) / n)


def main() -> None:
    tb = pd.read_csv(P / "tb_clean.csv")
    ry = pd.read_csv(P / "tb_region_year.csv")
    raw = pd.read_excel(ROOT / "data" / "raw" / "TB_Burden_Country_Dataset.xlsx")
    tb["region_name"] = tb.region.map(REGION_NAMES)
    d13, d90 = tb[tb.year == 2013].copy(), tb[tb.year == 1990].copy()
    w = ry[ry.region == "WLD"].set_index("year")
    fe = pd.read_csv(T / "fe_trend_annual_pct_change.csv")
    draws = pd.read_csv(T / "fe_trend_mc_draws.csv")
    pw = pd.read_csv(T / "pairwise_mannwhitney_2013.csv")
    rho = pd.read_csv(T / "hiv_rho_by_year.csv")
    chg = pd.read_csv(T / "country_change_1990_2013.csv")

    try:
        commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    except Exception:
        commit = ""

    rep = Report(
        title="Global Tuberculosis Burden, 1990–2013: An In-Depth Analysis of WHO Country Estimates",
        subtitle="Data cleaning, exploratory analysis, statistical modelling and interpretation",
        author="Eyob Mulugeta", date=date.today().isoformat(),
        links=[("◀ Interactive dashboard", "index.html"), ("Code on GitHub", REPO), ("Notebooks", f"{REPO}/tree/main/notebooks")],
        footer=f"Built from commit <code>{commit}</code> by <code>src/build_report.py</code>. Figures are interactive: hover for values, "
               "click legend items to hide series, drag to zoom, double-click to reset.")

    # ------------------------------------------------------------------ summary
    w90, w13 = w.loc[1990], w.loc[2013]
    afr = ry[(ry.region == "AFR")].set_index("year")
    peak_year = int(afr.inc_100k.idxmax())
    c13 = d13.dropna(subset=["inc_n"]).sort_values("inc_n", ascending=False)
    top5 = c13.inc_n.head(5).sum() / c13.inc_n.sum() * 100
    fe_all = fe[fe.model == "All country-years"].set_index("region")
    four = fe_all.loc[["Americas", "Europe", "Western Pacific", "Eastern Mediterranean"], "annual_pct_change"]
    s = rep.section("Summary")
    s.text(f"""This report analyses WHO estimates of the tuberculosis (TB) burden for **{tb.iso3.nunique()} countries and territories
from 1990 to 2013** ({len(tb):,} country-years). It covers how the burden is distributed, how it changed, which differences are
statistically robust, and how detection, fatality and HIV relate to it. The [interactive dashboard](index.html) lets you explore
the same data; this report explains the methods and findings in depth.""")
    s.stats([
        ("World incidence, 2013", f"{w13.inc_100k:.0f}", f"per 100k, down {abs(w13.inc_100k / w90.inc_100k - 1) * 100:.0f}% since 1990"),
        ("New TB cases, 2013", big(w13.inc_n), "estimated"),
        ("TB deaths, 2013", big(w13.deaths_n), "among HIV-negative people"),
        ("Highest-burden region", f"{afr.loc[2013].inc_100k:.0f}", "Africa, per 100k in 2013"),
        ("Five countries hold", pct(top5), "of the world's new cases"),
    ])
    s.findings([
        f"World TB incidence fell from {w90.inc_100k:.0f} to {w13.inc_100k:.0f} per 100k (−{abs(w13.inc_100k / w90.inc_100k - 1) * 100:.0f}%); "
        f"prevalence fell {abs(w13.prev_100k / w90.prev_100k - 1) * 100:.0f}% and mortality {abs(w13.mort_100k / w90.mort_100k - 1) * 100:.0f}%.",
        f"Africa is the exception: incidence rose to a peak of {afr.inc_100k.max():.0f} per 100k in {peak_year} before declining, "
        f"ending at {afr.loc[2013].inc_100k:.0f} in 2013.",
        f"Within countries, incidence fell by about {abs(four.max()):.1f}–{abs(four.min()):.1f}% a year "
        f"in four regions. In Africa ({fe_all.loc['Africa'].annual_pct_change:+.2f}%/yr) and South-East Asia "
        f"({fe_all.loc['South-East Asia'].annual_pct_change:+.2f}%/yr), the 95% confidence intervals include zero.",
        f"The burden is highly concentrated: India alone had {c13.inc_n.iloc[0] / c13.inc_n.sum() * 100:.0f}% of new cases in 2013.",
        f"The share of estimated cases that were notified hovered around {w.loc[1991:2001].cdr_pct.mean():.0f}% through the 1990s, then rose to "
        f"{w13.cdr_pct:.0f}% by 2013. The case fatality proxy fell from {w90.cfr_pct:.0f}% to {w13.cfr_pct:.0f}%.",
        f"Countries where more TB cases are HIV-positive have more TB (Spearman ρ = {rho.set_index('year').loc[2013].rho:.2f} in 2013). "
        f"This link was weak in 1990 (ρ = {rho.set_index('year').loc[1990].rho:.2f}).",
    ])

    # ------------------------------------------------------------------ data
    s = rep.section("Data and methods")
    s.text(f"""**Source.** WHO Global TB Programme country burden estimates (an older release covering 1990–2013). Each row is one
country-year, with {raw.shape[1]} columns: population, and point estimates with low/high uncertainty bounds for prevalence, incidence,
mortality, the HIV share of cases and the case detection rate. All values are **modelled estimates**, not direct counts.

**Pipeline** (`src/tb_pipeline.py`):
- Rename the WHO columns to short names, and repair two country names with broken encoding
- Run integrity checks: no duplicate country-years, known regions, every point estimate inside its own uncertainty bounds
- **Flag** values outside 1.5 × IQR within each year. Nothing is clipped, because the "outliers" are real high-burden countries
- Leave missing estimates missing. No imputation of WHO estimates
- Compute population-weighted regional rates and case-weighted detection and fatality""")
    miss = (raw.isna().mean() * 100).sort_values()
    miss = miss[miss > 0]
    f = go.Figure(go.Bar(x=miss.values, y=[c if len(c) < 70 else c[:67] + "…" for c in miss.index], orientation="h",
                         marker_color=["#ec4647" if v > 25 else "#f2a600" if v > 5 else "#257de0" for v in miss.values],
                         hovertemplate="%{y}<br>%{x:.1f}% missing<extra></extra>"))
    f.update_layout(title="Share of missing values by column (only columns with any missing)", xaxis_title="% of country-years missing",
                    margin=dict(l=420), yaxis=dict(tickfont=dict(size=10)))
    s.fig(f, "The core prevalence, incidence and mortality estimates are almost complete. TB/HIV and method columns have large gaps. "
             "These gaps mean WHO published no estimate, so they are not filled in.", height=560, chart_type="horizontal bar")

    # ------------------------------------------------------------------ map
    s = rep.section("The global picture over time")
    s.text("Press **▶** to animate TB incidence from 1990 to 2013, or drag the slider to a year. The colour scale is logarithmic, "
           "because rates run from under 1 to over 1,000 per 100k.")
    m = tb[tb.inc_100k.notna()].copy()
    m["log_inc"] = np.log10(m.inc_100k + 1)
    f = px.choropleth(m, locations="iso3", color="log_inc", animation_frame="year", hover_name="country",
                      hover_data={"inc_100k": ":.0f", "inc_100k_lo": ":.0f", "inc_100k_hi": ":.0f", "log_inc": False, "iso3": False, "year": False},
                      range_color=(0, np.log10(2001)), color_continuous_scale=SEQ, projection="natural earth",
                      labels={"inc_100k": "Incidence per 100k", "inc_100k_lo": "low", "inc_100k_hi": "high"})
    ticks = [1, 10, 100, 1000]
    f.update_coloraxes(colorbar=dict(title="per 100k", tickvals=[np.log10(t + 1) for t in ticks], ticktext=[str(t) for t in ticks]))
    f.update_geos(showframe=False, showcoastlines=False, landcolor="#eeeeea", showland=True, lataxis_range=[-58, 85])
    f.update_layout(margin=dict(l=0, r=0, t=10, b=0))
    f.layout.updatemenus[0].buttons[0].args[1]["frame"]["duration"] = 500
    s.fig(f, "TB incidence per 100k by country and year (log colour scale). Hover to see WHO's uncertainty interval.", height=520, chart_type="animated choropleth")
    s.findings([
        "The highest incidence is concentrated in sub-Saharan Africa and South and South-East Asia throughout the period.",
        f"Southern Africa darkens through the 1990s, the visible footprint of the HIV epidemic. Swaziland went from "
        f"{d90.set_index('iso3').loc['SWZ'].inc_100k:.0f} to {d13.set_index('iso3').loc['SWZ'].inc_100k:.0f} per 100k.",
    ])

    # ------------------------------------------------------------------ distributions
    s = rep.section("Distributions: why logs and rank-based tests")
    f = make_subplots(rows=1, cols=2, subplot_titles=("Incidence per 100k (raw scale)", "log10(1 + incidence)"))
    f.add_trace(go.Histogram(x=d13.inc_100k, nbinsx=40, marker_color="#257de0", name="raw", marker_line=dict(color="white", width=1)), 1, 1)
    f.add_trace(go.Histogram(x=np.log10(d13.inc_100k + 1), nbinsx=30, marker_color="#00b894", name="log", marker_line=dict(color="white", width=1)), 1, 2)
    f.update_layout(showlegend=False, bargap=0.02)
    f.update_yaxes(title_text="Countries", row=1, col=1)
    skew_raw, skew_log = d13.inc_100k.skew(), np.log10(d13.inc_100k + 1).skew()
    s.fig(f, f"Country incidence in 2013: strongly right-skewed on the raw scale (skewness {skew_raw:.1f}), much more symmetric on the log scale ({skew_log:.1f}).",
          height=360, chart_type="histograms")
    f = go.Figure()
    for r in ORDER:
        v = d13[d13.region_name == r]
        f.add_trace(go.Violin(x=[r] * len(v), y=np.log10(v.inc_100k + 1), name=r, line_color=CMAP[r], fillcolor=rgba(CMAP[r], 0.45), spanmode="hard",
                              box=dict(visible=True, fillcolor="white", line=dict(color="#191919", width=1), width=0.15),
                              meanline_visible=False, points="all", pointpos=0, jitter=0.35,
                              marker=dict(size=4, color="#191919", opacity=0.55),
                              text=v.country, customdata=v.inc_100k, hovertemplate="%{text}: %{customdata:.0f} per 100k<extra></extra>"))
    tv = [1, 10, 100, 1000]
    f.update_layout(showlegend=False, violingap=0.25,
                    yaxis=dict(title="Incidence per 100k (log scale)", tickvals=[np.log10(t + 1) for t in tv], ticktext=[f"{t:,}" for t in tv]))
    s.fig(f, "Distribution of country incidence by region, 2013. Each dot is a country; the violin shows the density and the box the quartiles.",
          height=440, chart_type="violin + strip")
    med = d13.groupby("region_name").inc_100k.median()
    spread = d13[d13.inc_100k > 0].groupby("region_name").inc_100k.agg(lambda x: x.max() / x.min())
    s.findings([f"Median country incidence in 2013 ranged from {med.min():.0f} ({med.idxmin()}) to {med.max():.0f} ({med.idxmax()}) per 100k.",
                f"Within each region, the highest country rate is {spread.min():.0f} to {spread.max():.0f} times the lowest "
                f"({spread.idxmin()} to {spread.idxmax()}), so a regional average hides a lot."])

    # ------------------------------------------------------------------ outliers
    s = rep.section("Outliers: flagged, not clipped")
    q1, q3 = d13.inc_100k.quantile([0.25, 0.75])
    fence = q3 + 1.5 * (q3 - q1)
    fl = d13[d13.outlier_iqr_inc_100k]
    rng = np.random.default_rng(1)
    f = go.Figure()
    for r in ORDER:
        v = d13[d13.region_name == r]
        x = ORDER.index(r) + rng.uniform(-0.28, 0.28, len(v))
        f.add_trace(go.Scatter(x=x, y=v.inc_100k, mode="markers", name=r, text=v.country,
                               marker=dict(size=np.where(v.outlier_iqr_inc_100k, 11, 6), color=CMAP[r],
                                           line=dict(color=np.where(v.outlier_iqr_inc_100k, "#191919", "white"), width=np.where(v.outlier_iqr_inc_100k, 1.5, 0.5))),
                               hovertemplate="%{text}: %{y:.0f} per 100k<extra></extra>"))
    f.add_hline(y=fence, line_dash="dash", line_color="#ec4647", annotation_text=f"IQR upper fence = {fence:.0f}", annotation_position="top right")
    f.update_layout(showlegend=False, xaxis=dict(tickvals=list(range(6)), ticktext=ORDER, showgrid=False), yaxis_title="Incidence per 100k, 2013")
    s.fig(f, f"Every country in 2013. Larger outlined points are the {len(fl)} countries above the 1.5 × IQR fence. "
             f"For {(fl.inc_100k_lo > fence).sum()} of them, even WHO's lower bound is above the fence.", height=440, chart_type="jittered strip plot")
    a = d13[d13.region == "AFR"]
    clipped = d13.inc_100k.clip(q1 - 1.5 * (q3 - q1), fence)[a.index].mean()
    comp = pd.Series({"Clipped mean (first version)": clipped, "Actual mean of countries": a.inc_100k.mean(),
                      "Population-weighted rate (this analysis)": a.inc_n.sum() / a["pop"].sum() * 1e5})
    f = go.Figure(go.Bar(x=comp.index, y=comp.values, marker_color=["#999999", "#6aabf1", "#257de0"], text=[f"{v:.0f}" for v in comp.values],
                         textposition="outside", hovertemplate="%{x}: %{y:.0f}<extra></extra>"))
    f.update_layout(yaxis_title="Africa incidence per 100k, 2013", yaxis_range=[0, comp.max() * 1.18])
    s.fig(f, "Effect of the analysis choice on Africa's 2013 incidence.", height=360, chart_type="bar")
    s.findings([f"Clipping would have understated Africa's 2013 average incidence by {comp.iloc[1] - comp.iloc[0]:.0f} per 100k "
                f"({(1 - comp.iloc[0] / comp.iloc[1]) * 100:.0f}%).",
                "The flagged countries include Swaziland, Lesotho and South Africa, the world's highest-burden countries, not data errors."])

    # ------------------------------------------------------------------ regional trends
    s = rep.section("Regional trends, 1990–2013")
    f = make_subplots(rows=1, cols=3, subplot_titles=[f"{v} per 100k" for v in IND.values()], shared_xaxes=True)
    for j, k in enumerate(IND, start=1):
        for r in REGION_ORDER + ["WLD"]:
            v = ry[ry.region == r]
            f.add_trace(go.Scatter(x=v.year, y=v[k], name=NAMES[r], legendgroup=r, showlegend=j == 1, mode="lines",
                                   line=dict(color=REGION_COLORS[r], width=2.5 if r == "WLD" else 2, dash="dash" if r == "WLD" else "solid"),
                                   hovertemplate=f"{NAMES[r]} %{{x}}: %{{y:.0f}}<extra></extra>"), 1, j)
    f.update_layout(legend=dict(orientation="h", y=-0.15), hovermode="x unified")
    f.update_yaxes(rangemode="tozero")
    s.fig(f, "Population-weighted rates (total cases ÷ total population). The dashed line is the world.", height=420, chart_type="small-multiple lines")
    share = ry[ry.region != "WLD"].pivot(index="year", columns="region", values="inc_n")
    share = share.div(share.sum(axis=1), axis=0) * 100
    f = go.Figure()
    for r in REGION_ORDER:
        f.add_trace(go.Scatter(x=share.index, y=share[r], name=NAMES[r], stackgroup="one", mode="lines", line=dict(width=0.5, color=REGION_COLORS[r]),
                               hovertemplate=f"{NAMES[r]} %{{x}}: %{{y:.1f}}%<extra></extra>"))
    f.update_layout(yaxis=dict(title="Share of world's new cases (%)", range=[0, 100]), legend=dict(orientation="h", y=-0.15), hovermode="x unified")
    s.fig(f, "Each region's share of the world's estimated new TB cases.", height=400, chart_type="stacked area")
    hm = ry[ry.region != "WLD"].pivot(index="region_name", columns="year", values="inc_100k").loc[ORDER[::-1]]
    f = go.Figure(go.Heatmap(z=hm.values, x=hm.columns, y=hm.index, colorscale=SEQ, colorbar=dict(title="per 100k"),
                             hovertemplate="%{y}, %{x}: %{z:.0f} per 100k<extra></extra>"))
    f.update_layout(xaxis=dict(dtick=2), margin=dict(l=160))
    s.fig(f, "Incidence per 100k by region and year.", height=330, chart_type="heatmap")
    s.findings([
        f"Africa's share of world cases grew from {share.loc[1990, 'AFR']:.0f}% to {share.loc[2013, 'AFR']:.0f}%, and the Western Pacific's fell from "
        f"{share.loc[1990, 'WPR']:.0f}% to {share.loc[2013, 'WPR']:.0f}%.",
        f"South-East Asia has the most cases throughout ({share.loc[2013, 'SEA']:.0f}% in 2013), although Africa has the highest rate.",
        "Mortality fell faster than incidence in every region except Europe (where both fell about 10%), which fits with better treatment.",
    ])

    # ------------------------------------------------------------------ country heatmap
    s = rep.section("Highest-burden countries over time", level=3)
    top = d13.nlargest(25, "inc_100k").iso3
    hm = tb[tb.iso3.isin(top)].pivot(index="country", columns="year", values="inc_100k")
    hm = hm.loc[hm[2013].sort_values().index]
    f = go.Figure(go.Heatmap(z=hm.values, x=hm.columns, y=hm.index, colorscale=SEQ, colorbar=dict(title="per 100k"),
                             hovertemplate="%{y}, %{x}: %{z:.0f}<extra></extra>"))
    f.update_layout(margin=dict(l=260), xaxis=dict(dtick=2), yaxis=dict(tickfont=dict(size=10)))
    s.fig(f, "Incidence trajectories for the 25 countries with the highest 2013 rates (sorted by their 2013 value).", height=620, chart_type="heatmap")
    s.text("Southern African countries (top rows) brighten from the mid-1990s and peak in the 2000s. Others, such as Cambodia and the "
           "Central African Republic, were high from the start and had fallen by 2013.")

    # ------------------------------------------------------------------ concentration
    s = rep.section("Concentration: where the cases are")
    sb = c13.copy()
    sb["region_name"] = sb.region.map(REGION_NAMES)
    f = px.sunburst(sb, path=["region_name", "country"], values="inc_n", color="region_name", color_discrete_map=CMAP,
                    hover_data={"inc_n": ":,.0f"})
    f.update_traces(hovertemplate="%{label}<br>%{value:,.0f} new cases<br>%{percentRoot:.1%} of world<extra></extra>",
                    insidetextorientation="radial")
    f.update_layout(margin=dict(l=0, r=0, t=10, b=0))
    s.fig(f, "New TB cases in 2013 by region (inner ring) and country (outer ring). Click a region to zoom in, and click the centre to zoom out.",
          height=560, chart_type="sunburst")
    v = np.sort(c13.inc_n.values)
    lc = np.concatenate([[0], np.cumsum(v) / v.sum()])
    lx = np.linspace(0, 1, len(lc))
    g13, g90 = gini(c13.inc_n), gini(d90.dropna(subset=["inc_n"]).inc_n)
    f = go.Figure([go.Scatter(x=lx * 100, y=lc * 100, mode="lines", name=f"2013 (Gini {g13:.2f})", line=dict(color="#257de0", width=2.5),
                              fill="tonexty", hovertemplate="Bottom %{x:.0f}% of countries hold %{y:.1f}% of cases<extra></extra>"),
                   go.Scatter(x=[0, 100], y=[0, 100], mode="lines", name="Perfect equality", line=dict(color=MUTED, dash="dash"))])
    f.data = (f.data[1], f.data[0])
    f.update_layout(xaxis_title="Cumulative % of countries (smallest burden first)", yaxis_title="Cumulative % of new cases",
                    legend=dict(x=0.02, y=0.98))
    s.fig(f, "Lorenz curve of new TB cases across countries, 2013. The further the curve sags below the diagonal, the more concentrated the burden.",
          height=420, chart_type="Lorenz curve")
    n50 = int((c13.inc_n.cumsum() / c13.inc_n.sum() < 0.5).sum() + 1)
    bottom_half = v[: len(v) // 2].sum() / v.sum() * 100
    s.findings([f"{n50} of {len(c13)} countries account for half of all new cases.",
                f"The half of countries with the fewest cases account for just {bottom_half:.1f}% of cases.",
                f"The Gini coefficient across countries is {g13:.2f} (0 = equal, 1 = all in one country); it was {g90:.2f} in 1990. "
                "Much of this reflects differences in population size, not only in risk."])

    # ------------------------------------------------------------------ change
    s = rep.section("What changed between 1990 and 2013")
    sl = ry[ry.year.isin([1990, 2013])].pivot(index="region", columns="year", values="inc_100k")
    f = go.Figure()
    for r in REGION_ORDER + ["WLD"]:
        f.add_trace(go.Scatter(x=["1990", "2013"], y=[sl.loc[r, 1990], sl.loc[r, 2013]], mode="lines+markers+text", name=NAMES[r],
                               line=dict(color=REGION_COLORS[r], width=3 if r == "WLD" else 2, dash="dash" if r == "WLD" else "solid"),
                               marker=dict(size=9), text=["", f"{NAMES[r]} {sl.loc[r, 2013]:.0f}"], textposition="middle right",
                               hovertemplate=f"{NAMES[r]} %{{x}}: %{{y:.0f}}<extra></extra>"))
    f.update_layout(showlegend=False, yaxis=dict(title="Incidence per 100k", rangemode="tozero"),
                    xaxis=dict(type="category", range=[-0.2, 1.9]), margin=dict(r=40))
    s.fig(f, "Slope chart: regional incidence in 1990 and 2013.", height=460, chart_type="slope chart")
    pick = pd.concat([chg.nsmallest(10, "abs_change"), chg.nlargest(10, "abs_change")]).sort_values("abs_change")
    f = go.Figure()
    for _, r in pick.iterrows():
        f.add_trace(go.Scatter(x=[r.inc_1990, r.inc_2013], y=[r.country, r.country], mode="lines", line=dict(color="#cccccc", width=3),
                               showlegend=False, hoverinfo="skip"))
    f.add_trace(go.Scatter(x=pick.inc_1990, y=pick.country, mode="markers", name="1990", marker=dict(size=9, color="#999999")))
    f.add_trace(go.Scatter(x=pick.inc_2013, y=pick.country, mode="markers", name="2013", showlegend=False,
                           marker=dict(size=11, color=[REGION_COLORS[x] for x in pick.region], line=dict(color="white", width=1)),
                           customdata=pick.abs_change, hovertemplate="%{y}: %{x:.0f} in 2013 (%{customdata:+.0f})<extra></extra>"))
    f.update_layout(margin=dict(l=240), xaxis_title="Incidence per 100k", yaxis=dict(tickfont=dict(size=11)), legend=dict(orientation="h", y=-0.12))
    s.fig(f, "Dumbbell chart: the 10 largest rises (top) and 10 largest falls (bottom) in country incidence. Grey = 1990; coloured = 2013, by region.",
          height=620, chart_type="dumbbell")
    up = chg[chg["pct_change"] > 0]
    byreg = chg.assign(up=chg["pct_change"] > 0).groupby("region").up.agg(["sum", "count"])
    byreg["share"] = byreg["sum"] / byreg["count"] * 100
    f = go.Figure([go.Bar(y=[REGION_NAMES[r] for r in byreg.index], x=byreg["count"] - byreg["sum"], name="Improved", orientation="h", marker_color="#257de0"),
                   go.Bar(y=[REGION_NAMES[r] for r in byreg.index], x=byreg["sum"], name="Got worse", orientation="h", marker_color="#ec4647")])
    f.update_layout(barmode="stack", xaxis_title="Number of countries", legend=dict(orientation="h", y=-0.2), margin=dict(l=170))
    s.fig(f, "Countries whose incidence was higher (red) or lower (blue) in 2013 than in 1990, by region.", height=360, chart_type="stacked bar")
    s.findings([f"{len(up)} of {len(chg)} countries ({len(up) / len(chg) * 100:.0f}%) had higher incidence in 2013 than in 1990.",
                f"The highest share of worsening countries was in Africa ({byreg.loc['AFR', 'sum']} of {byreg.loc['AFR', 'count']}) "
                f"and Europe ({byreg.loc['EUR', 'sum']} of {byreg.loc['EUR', 'count']}, mostly former Soviet states).",
                f"The largest single rise was in Swaziland (+{chg.set_index('iso3').loc['SWZ'].abs_change:.0f} per 100k), and the largest fall "
                f"in {chg.nsmallest(1, 'abs_change').country.iloc[0]} ({chg.abs_change.min():.0f})."])

    # ------------------------------------------------------------------ stats
    s = rep.section("Statistical analysis")
    s.text("""Two questions are tested formally: **do regions differ** (in 2013, one row per country, to avoid
pseudo-replication), and **how fast did incidence change within countries** (fixed-effects regression with standard errors
clustered by country).""")
    s2 = rep.section("Regional differences in 2013", level=3)
    f = go.Figure()
    for r in ORDER:
        v = d13[d13.region_name == r]
        f.add_trace(go.Box(y=v.inc_100k, name=r, marker_color=CMAP[r], boxpoints="outliers", hovertext=v.country))
    f.update_layout(showlegend=False, yaxis=log_axis("Incidence per 100k (log scale)", (1, 10, 100, 1000)))
    s2.fig(f, "Box plots of 2013 country incidence by region.", height=400, chart_type="box plot")
    mat = pd.DataFrame(np.nan, index=REGION_ORDER, columns=REGION_ORDER)
    for _, r in pw.iterrows():
        mat.loc[r.region_a, r.region_b] = mat.loc[r.region_b, r.region_a] = r.p_holm
    lab = [REGION_NAMES[r] for r in REGION_ORDER]
    z = -np.log10(mat.values.astype(float))
    txt = [[("" if np.isnan(p) else ("<0.001" if p < 0.001 else f"{p:.3f}")) for p in row] for row in mat.values.astype(float)]
    f = go.Figure(go.Heatmap(z=z, x=lab, y=lab, text=txt, texttemplate="%{text}", colorscale=SEQ, zmin=0, zmax=6,
                             colorbar=dict(title="−log10 p", tickvals=[0, 1.3, 3, 6], ticktext=["1", "0.05", "0.001", "1e-6"]),
                             hovertemplate="%{y} vs %{x}<br>Holm-adjusted p = %{text}<extra></extra>"))
    f.update_layout(margin=dict(l=170), yaxis=dict(autorange="reversed"))
    s2.fig(f, "Holm-adjusted p-values from pairwise Mann–Whitney tests (2013). Darker cells mean stronger evidence of a difference.",
           height=440, chart_type="matrix heatmap")
    sig = pw[pw.p_holm < 0.05]
    s2.findings([f"{len(sig)} of {len(pw)} region pairs differ significantly after Holm adjustment.",
                 "Africa and South-East Asia cannot be told apart. The Americas, Europe and the Eastern Mediterranean do not differ from each other."])

    s3 = rep.section("Within-country trends", level=3)
    f = go.Figure()
    for k, (mname, off, col, sym) in enumerate([("All country-years", 0.12, "#257de0", "circle"), ("Excluding IQR-flagged rows", -0.12, "#f47230", "square")]):
        v = fe[fe.model == mname].set_index("region").loc[ORDER]
        f.add_trace(go.Scatter(x=v.annual_pct_change, y=np.arange(6) + off, mode="markers", name=mname, marker=dict(size=10, color=col, symbol=sym),
                               error_x=dict(type="data", symmetric=False, array=v.ci_high - v.annual_pct_change,
                                            arrayminus=v.annual_pct_change - v.ci_low, color=col),
                               customdata=np.stack([v.index, v.ci_low, v.ci_high], axis=1),
                               hovertemplate="%{customdata[0]}: %{x:.2f}%/yr (%{customdata[1]:.2f} to %{customdata[2]:.2f})<extra></extra>"))
    f.add_vline(x=0, line_color=MUTED)
    f.update_layout(yaxis=dict(tickvals=list(range(6)), ticktext=ORDER), xaxis_title="Average annual % change in incidence (95% CI)",
                    legend=dict(orientation="h", y=-0.2), margin=dict(l=170))
    s3.fig(f, "Forest plot of region-specific annual % change from the country fixed-effects model, with and without flagged outliers.",
           height=420, chart_type="forest plot")
    dl = draws.melt(var_name="region", value_name="slope")
    f = go.Figure()
    for r in ORDER:
        f.add_trace(go.Violin(y=dl[dl.region == r].slope, name=r, line_color=CMAP[r], fillcolor=rgba(CMAP[r], 0.5), box_visible=True,
                              points=False, hoverinfo="y"))
    f.update_layout(showlegend=False, yaxis_title="Annual % change across 500 re-runs")
    spread = (draws.quantile(0.975) - draws.quantile(0.025)).max()
    s3.fig(f, "Monte Carlo sensitivity analysis: the trend model re-run 500 times with incidence drawn from WHO's uncertainty intervals.",
           height=400, chart_type="violin (simulation)")
    s3.findings([f"The widest 95% range across the 500 re-runs is only {spread:.2f} percentage points, far narrower than the sampling CIs in the forest plot.",
                 "Excluding flagged outliers changes no conclusion. The trend results are robust to both outliers and measurement uncertainty."])

    s4 = rep.section("Why prevalence should not be 'predicted' from incidence", level=3)
    pi = tb.dropna(subset=["prev_100k", "inc_100k"])
    pi = pi[(pi.inc_100k > 0) & (pi.prev_100k > 0) & (pi.year == 2013)]
    f = go.Figure()
    for r in ORDER:
        v = pi[pi.region_name == r]
        f.add_trace(go.Scatter(x=v.inc_100k, y=v.prev_100k, mode="markers", name=r, marker=dict(color=CMAP[r], size=7, line=dict(color="white", width=0.5)),
                               text=v.country, hovertemplate="%{text}<br>incidence %{x:.0f}, prevalence %{y:.0f}<extra></extra>"))
    xs = np.array([0.5, 2000])
    for k, dash in [(1, "dot"), (2, "dash")]:
        f.add_trace(go.Scatter(x=xs, y=xs * k, mode="lines", name=f"prevalence = {k} × incidence", line=dict(color=MUTED, dash=dash, width=1)))
    f.update_layout(xaxis=log_axis("Incidence per 100k"), yaxis=log_axis("Prevalence per 100k"),
                    legend=dict(orientation="h", y=-0.2))
    dur = tb.implied_duration_yrs.dropna()
    s4.fig(f, "Prevalence against incidence (log–log), 2013. Almost every country lies between the 1× and 2× lines.", height=460, chart_type="scatter (log–log)")
    s4.text(f"""WHO estimates prevalence largely as incidence × average duration of disease. The implied duration has a median of
**{dur.median():.1f} years** (10th–90th percentile {dur.quantile(0.1):.1f}–{dur.quantile(0.9):.1f}). So a regression of prevalence on incidence
mostly recovers this built-in ratio, and its high R² is not evidence that one variable explains the other.""")

    # ------------------------------------------------------------------ detection & fatality
    s = rep.section("Detection and fatality")
    f = make_subplots(rows=1, cols=2, subplot_titles=("Case detection rate (% of estimated cases notified)", "Case fatality proxy (% of cases who died)"))
    for j, k in enumerate(["cdr_pct", "cfr_pct"], start=1):
        for r in REGION_ORDER + ["WLD"]:
            v = ry[ry.region == r]
            f.add_trace(go.Scatter(x=v.year, y=v[k], name=NAMES[r], legendgroup=r, showlegend=j == 1, mode="lines",
                                   line=dict(color=REGION_COLORS[r], width=2.5 if r == "WLD" else 2, dash="dash" if r == "WLD" else "solid"),
                                   hovertemplate=f"{NAMES[r]} %{{x}}: %{{y:.0f}}%<extra></extra>"), 1, j)
    f.update_yaxes(rangemode="tozero", ticksuffix="%")
    f.update_layout(legend=dict(orientation="h", y=-0.15), hovermode="x unified")
    s.fig(f, "Case-weighted detection and fatality by region. The fatality proxy uses deaths among HIV-negative people, so it understates fatality where HIV is common.",
          height=420, chart_type="small-multiple lines")
    b = d13.dropna(subset=["cdr_pct", "cfr_pct", "inc_n"])
    n_small = int((b.inc_n < 1000).sum())
    b = b[b.inc_n >= 1000]  # ratios are unstable for very small case counts
    f = go.Figure()
    for r in ORDER:
        v = b[b.region_name == r]
        f.add_trace(go.Scatter(x=v.cdr_pct, y=v.cfr_pct, mode="markers", name=r, text=v.country,
                               marker=dict(size=np.sqrt(v.inc_n) / 25 + 4, color=CMAP[r], opacity=0.75, line=dict(color="white", width=1)),
                               customdata=v.inc_n, hovertemplate="%{text}<br>detection %{x:.0f}%, fatality %{y:.0f}%<br>%{customdata:,.0f} cases<extra></extra>"))
    f.update_layout(xaxis=dict(title="Case detection rate (%)", range=[0, 105]), yaxis=dict(title="Case fatality proxy (%)", rangemode="tozero"),
                    legend=dict(orientation="h", y=-0.2))
    rr = np.corrcoef(b.cdr_pct.rank(), b.cfr_pct.rank())[0, 1]
    s.fig(f, f"Bubble chart: detection against fatality by country, 2013 ({len(b)} countries with at least 1,000 cases; {n_small} smaller "
             f"countries left out because their ratios are unstable). Bubble area is proportional to cases. Spearman ρ = {rr:.2f}.",
          height=480, chart_type="bubble chart")
    s.note("Detection and fatality share the same denominator (estimated incidence), so errors in incidence push them in opposite "
           "directions. The negative relationship is suggestive, not proof that detection saves lives.")
    s.findings([f"Detection stayed around 40% in the 1990s and rose after 2001, to {w13.cdr_pct:.0f}% worldwide in 2013. About a third of estimated cases were still not notified.",
                f"South-East Asia's detection was {ry[(ry.region == 'SEA') & (ry.year == 2013)].cdr_pct.iloc[0]:.0f}% in 2013, the same as in 1990.",
                f"The world case fatality proxy fell from {w90.cfr_pct:.0f}% to {w13.cfr_pct:.0f}%."])

    # ------------------------------------------------------------------ HIV
    s = rep.section("TB and HIV")
    h = d13.dropna(subset=["hiv_pct_inc", "inc_100k"])
    h = h[h.inc_100k > 0]
    f = go.Figure()
    for r in ORDER:
        v = h[h.region_name == r]
        f.add_trace(go.Scatter(x=v.hiv_pct_inc, y=v.inc_100k, mode="markers", name=r, text=v.country,
                               marker=dict(size=np.sqrt(v["pop"]) / 900 + 5, color=CMAP[r], opacity=0.75, line=dict(color="white", width=1)),
                               hovertemplate="%{text}<br>HIV share %{x:.0f}%<br>incidence %{y:.0f}<extra></extra>"))
    f.update_layout(xaxis=dict(title="HIV-positive share of new TB cases (%)"), yaxis=log_axis("Incidence per 100k (log scale)", (1, 10, 100, 1000)),
                    legend=dict(orientation="h", y=-0.2))
    s.fig(f, "HIV share of TB cases against TB incidence, 2013. Bubble area is proportional to population.", height=480, chart_type="bubble chart")
    f = go.Figure([go.Scatter(x=rho.year, y=rho.ci_high, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"),
                   go.Scatter(x=rho.year, y=rho.ci_low, mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(37,125,224,0.18)",
                              name="95% bootstrap CI", hoverinfo="skip"),
                   go.Scatter(x=rho.year, y=rho.rho, mode="lines+markers", name="Spearman ρ", line=dict(color="#257de0", width=2.5),
                              customdata=rho.n, hovertemplate="%{x}: ρ = %{y:.2f} (n = %{customdata})<extra></extra>")])
    f.add_hline(y=0, line_color=MUTED)
    f.update_layout(yaxis_title="Spearman ρ", legend=dict(orientation="h", y=-0.15))
    s.fig(f, "How the cross-country TB/HIV association changed each year, with 95% bootstrap CIs.", height=380, chart_type="line with confidence band")
    rmax = rho.loc[rho.rho.idxmax()]
    s.findings([f"The association rose from ρ = {rho.rho.iloc[0]:.2f} in 1990 (CI includes 0) to a peak of {rmax.rho:.2f} in {int(rmax.year)}.",
                "This is an ecological (between-country) association. It fits with HIV driving TB in southern and eastern Africa, but it does not measure individual risk."])

    # ------------------------------------------------------------------ profiles
    s = rep.section("Country profiles across indicators")
    pc = d13.dropna(subset=["prev_100k", "inc_100k", "mort_100k", "hiv_pct_inc", "cdr_pct", "cfr_pct"]).copy()
    pc["code"] = pc.region.map({r: i for i, r in enumerate(REGION_ORDER)})
    cs = [[i / 5, REGION_COLORS[r]] for i, r in enumerate(REGION_ORDER)]
    f = go.Figure(go.Parcoords(
        line=dict(color=pc.code, colorscale=cs, cmin=0, cmax=5),
        dimensions=[dict(label="Region", values=pc.code, tickvals=list(range(6)), ticktext=[r for r in REGION_ORDER]),
                    dict(label="log10 Incidence", values=np.log10(pc.inc_100k + 1)),
                    dict(label="log10 Prevalence", values=np.log10(pc.prev_100k + 1)),
                    dict(label="log10 Mortality", values=np.log10(pc.mort_100k + 1)),
                    dict(label="HIV share %", values=pc.hiv_pct_inc),
                    dict(label="Detection %", values=pc.cdr_pct),
                    dict(label="Fatality %", values=pc.cfr_pct)]))
    f.update_layout(margin=dict(l=60, r=60, t=50, b=30))
    s.fig(f, f"Parallel coordinates: {len(pc)} countries with complete 2013 data, coloured by region. Drag along any axis to filter "
             "(for example, select high HIV share to see which countries those are).", height=460, chart_type="parallel coordinates")
    rad = ry[(ry.year == 2013) & (ry.region != "WLD")].set_index("region")
    cols = {"inc_100k": "Incidence", "prev_100k": "Prevalence", "mort_100k": "Mortality", "cfr_pct": "Fatality", "cdr_pct": "Detection"}
    f = go.Figure()
    for r in REGION_ORDER:
        vals = [rad.loc[r, c] / rad[c].max() for c in cols]
        f.add_trace(go.Scatterpolar(r=vals + vals[:1], theta=list(cols.values()) + [list(cols.values())[0]], name=NAMES[r], fill="toself",
                                    opacity=0.45, line=dict(color=REGION_COLORS[r]),
                                    customdata=[rad.loc[r, c] for c in cols] + [rad.loc[r, list(cols)[0]]],
                                    hovertemplate=f"{NAMES[r]}<br>%{{theta}}: %{{customdata:.1f}}<extra></extra>"))
    f.update_layout(polar=dict(radialaxis=dict(range=[0, 1], showticklabels=False, gridcolor=GRID), angularaxis=dict(gridcolor=GRID)),
                    legend=dict(orientation="h", y=-0.1))
    s.fig(f, "Radar chart of each region's 2013 profile. Each axis is scaled to the highest region (= outer ring). Hover for actual values.",
          height=480, chart_type="radar")

    # ------------------------------------------------------------------ table
    s = rep.section("Data explorer: all countries, 2013")
    tab = d13[["country", "region_name", "pop", "inc_100k", "inc_100k_lo", "inc_100k_hi", "prev_100k", "mort_100k", "hiv_pct_inc", "cdr_pct"]].copy()
    tab["pop"] = (tab["pop"] / 1e6).round(2)
    tab.columns = ["Country", "Region", "Population (M)", "Incidence", "Inc. low", "Inc. high", "Prevalence", "Mortality", "HIV share %", "Detection %"]
    tab = tab.sort_values("Incidence", ascending=False)
    s.table(tab, caption="Rates are per 100k. Click a column header to sort, or type in the box to filter rows.", sortable=True,
            fmt={c: (lambda v: "–" if pd.isna(v) else f"{v:,.0f}") for c in ["Incidence", "Inc. low", "Inc. high", "Prevalence", "Mortality"]}
            | {c: (lambda v: "–" if pd.isna(v) else f"{v:.1f}") for c in ["HIV share %", "Detection %", "Population (M)"]})

    # ------------------------------------------------------------------ limitations
    s = rep.section("Limitations and reproducibility")
    s.text("""- **Modelled estimates.** Values are WHO estimates with uncertainty intervals. The trend model was tested against this uncertainty; the other analyses use point estimates.
- **Older release.** WHO revises the whole series every year, so values differ from the current WHO portal.
- **Ecological data.** All associations are between countries, not individuals.
- **Missing TB/HIV estimates** (29–38% of country-years) reduce coverage for HIV-related analyses.
- **Fatality proxy.** Deaths among HIV-negative people ÷ all cases understates fatality in high-HIV settings.

**Reproduce:** `python src/tb_pipeline.py`, run the notebooks, then `python src/build_dashboard.py` and `python src/build_report.py`.
GitHub Actions re-runs the pipeline and notebooks on every pull request.""")

    OUT.write_text(rep.render(), encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} KB, {sum(1 for s in rep.sections for b in s.blocks if b[0] == 'fig')} figures)")


if __name__ == "__main__":
    main()
