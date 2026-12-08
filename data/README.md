# Data

## `raw/TB_Burden_Country_Dataset.xlsx`

WHO Global Tuberculosis Programme country-level TB burden estimates, 1990–2013
(5,120 country-years, 219 countries and territories, 47 columns). This is an
older release: WHO revises the whole historical series in every Global TB
Report, so values here will not match the current WHO TB data portal exactly.

The file is kept unchanged. Every derived file is produced from it by
`src/tb_pipeline.py`.

Main variables used in the analysis (short names are created in the pipeline):

| Short name | Original WHO column | Unit |
|---|---|---|
| `pop` | Estimated total population number | people |
| `prev_100k` | Estimated prevalence of TB (all forms) per 100 000 population | per 100k |
| `inc_100k` | Estimated incidence (all forms) per 100 000 population | per 100k |
| `mort_100k` | Estimated mortality of TB cases (all forms, excluding HIV) per 100 000 population | per 100k |
| `hiv_pct_inc` | Estimated HIV in incident TB (percent) | % |
| `cdr_pct` | Case detection rate (all forms), percent | % |

Each estimate has a `_lo` / `_hi` uncertainty bound. Absolute counts
(`prev_n`, `inc_n`, `deaths_n`) are used to compute population-weighted
regional rates.

## `processed/` (generated, do not edit by hand)

- `tb_clean.csv`: one row per country-year with short column names, an
  `outlier_iqr_*` flag for each main rate, and log-transformed rates. **No
  values are clipped or imputed.**
- `tb_region_year.csv`: population-weighted regional rates by year.
