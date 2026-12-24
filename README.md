# CropCast

[![CI](https://github.com/alam-hira/cropcast/actions/workflows/ci.yml/badge.svg)](https://github.com/alam-hira/cropcast/actions/workflows/ci.yml)

My MSc coursework forecast countries' agricultural export values with a neural network and
scored **R² = −0.30** — worse than guessing the mean — because the pipeline quietly rewrote
its own test labels, imputed the target it was predicting, and never checked a baseline.
**CropCast is the rebuild**: FAOSTAT data fetched under CC BY 4.0, leakage-free rolling-origin
backtesting over **198 countries**, per-country evaluation against naïve baselines in
log-growth space.

**Headline (real numbers, generated 2026-07-17):** the best model — plain **Ridge regression**
— beats "copy last year's value" in **71% of countries at a 3-year horizon** (median relative
MAE **0.81**, i.e. ~19% lower error than persistence). At 1 year, persistence is nearly
unbeatable. The neural network is *not* the winner — and that honest result is the point.

![Median RelMAE by horizon](reports/median_relmae_by_horizon.png)

*Below the grey line (persistence = 1.0) is better. Ridge and the MLP pull furthest ahead at
3 years; gradient boosting trails them; drift — extrapolating the recent trend — is worse than
doing nothing.*

## What it found

All numbers come from the generated [`reports/results.md`](reports/results.md); nothing is
hand-typed. Median RelMAE vs persistence at horizon 3 (FULL feature set), with the share of
countries beaten:

| Model | Median RelMAE (h=3) | Win rate | Verdict |
|---|---|---|---|
| persistence | 1.000 | — | the baseline ("copy the old value") |
| drift | 1.164 | 37.2% | worse than persistence |
| **ridge** | **0.808** | **71.3%** | best — a simple linear model |
| gradient boosting | 0.959 | 56.4% | barely beats persistence |
| mlp | 0.830 | 68.1% | competitive, not the winner |

- **ML beats persistence, modestly, and more as the horizon grows.** At 1 year the gains are
  small; at 3 years they are clearest.
- **Simpler is better.** Ridge beats gradient boosting and edges the MLP — which is exactly why
  this rebuild uses scikit-learn and no TensorFlow.
- **The agronomic covariates add almost nothing.** Adding production-index and pesticide
  log-growths (the FULL set) barely changes the result versus a country's own export history
  (AR): Ridge at h=3 is 0.805 (AR) vs 0.808 (FULL). The built-in ablation answers its own
  question.
- **The 2020 COVID trade shock is unpredictable three years out — and the report shows it**
  (pooled RelMAE at target year 2020 is 1.95, versus 0.68–0.91 for 2021–2024) instead of
  averaging it away.

## The postmortem

The 2024 version failed in ways that are worth studying precisely because they are common.
[`docs/POSTMORTEM.md`](docs/POSTMORTEM.md) walks through each finding and the exact CropCast
mechanism that makes it impossible. The original code and results are archived in
[`legacy/2024-coursework/`](legacy/2024-coursework/) so each finding can be checked. In brief:

1. Outlier "means" overwrote real values, **including test labels** → targets are never modified.
2. Zeros became NaN and were kNN-imputed, **including the target** → no imputation exists here.
3. Feature selection used the whole dataset → features are fixed in advance; scalers fit only
   on training data, checked by a leakage tripwire.
4. There was no baseline → baselines come first; the headline metric *is* the comparison.
5. Deep nets trained on ~12 rows per country → one pooled model, per-country evaluation.
6. Metrics were raw pooled dollars (and a meaningless 101% MAPE) → scale-aware per-country
   ratios; median and win rate, not a dollar total.
7. Incompatible units were summed → a single FAOSTAT aggregate item in one unit, or the build
   halts.

## Method (one paragraph)

Export value of the total-agriculture aggregate item is taken per country-year, kept only when
present and positive (no imputation), and modelled in **log-growth space** so an 8% change reads
the same for the USA and Vanuatu. Training examples pair features observable at an origin year
`t` (the three most recent 1-year export log-growths, optionally plus the same lags for the
production index and pesticide use) with the target growth `h` years later. A **rolling-origin**
backtest trains only on pairs fully observed by each origin and forecasts the future; scoring is
a per-country MASE-style ratio against persistence. Every excluded data point is counted and the
totals must reconcile or the run fails. Full tour: [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md).

## Reproduce

Requires Python ≥ 3.11 and no API keys; the only network access is a one-time FAOSTAT bulk
download (~280 MB, cached outside the repo). The test suite and CI are fully offline.

```bash
# 1. Environment
python -m venv .venv
# Windows (PowerShell):   .venv\Scripts\Activate.ps1
# macOS/Linux (bash):     source .venv/bin/activate
pip install -e ".[dev]"

# 2. Quality gate (lint + format check + type check + tests with coverage)
python tasks.py check      # or: make check   (identical; CI runs `make check`)

# 3. Run the pipeline
cropcast fetch     # download + cache FAOSTAT bulk data (network, one-time)
cropcast run       # build panel, backtest, score  (offline once fetched)
cropcast report    # write reports/results.md, the per-country CSV, and charts
```

## Honest limitations

- Annual macro data give ~30–60 usable years per country; even pooled, long-horizon
  macro forecasting from a few variables is intrinsically hard. "Nothing beats persistence by
  much" is a plausible and honest finding, not a bug.
- Export values are current US$: exchange-rate and inflation effects are not deflated.
- FAOSTAT revises history; results are tied to the recorded access date (15 July 2026).
- **The most recent target year is partly estimated.** FAOSTAT's latest year (2024 in this
  snapshot) mixes provisional figures with finalised official ones — roughly **40%** of 2024
  export values are FAO estimates or figures sourced from international organisations rather
  than official reported data (119 official against 34 estimated and 46 international-
  organisation, versus ~24% non-official in 2023). Because the three-year headline forecasts to
  the most recent years, part of what the model is scored against at the far horizon is itself
  an estimate, not confirmed truth. This adds noise to the h=3 results independent of model
  quality, and compounds the COVID-era unpredictability already visible in the per-year
  breakdown. These counts are tied to the access date; FAO revises history, so a fresh fetch
  will differ.
- The panel is per-country by construction: FAOSTAT's regional/economic-group aggregates are
  dropped, and so are the nested roll-ups and dissolved states that sit below that cut (the
  "China" total over its four reporting economies, USSR, Yugoslav SFR, …), so no economy is
  counted twice. Every excluded area is counted in the report. The deny-list is explicit and
  tied to FAOSTAT's area codes, so a *newly added* nested area would not be caught
  automatically — see [`docs/DECISIONS.md`](docs/DECISIONS.md).
- A pooled model assumes partially shared growth dynamics; genuinely different mechanisms are
  captured only through the input features. No country-identity features in core; no uncertainty
  intervals; no causal claims.

## Licence and attribution

Code is MIT ([`LICENSE`](LICENSE)). Data is FAOSTAT under CC BY 4.0; per-domain verification and
the mandated citations are in [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) and
[`NOTICE`](NOTICE), and are reproduced in the generated report:

> FAO. 2025. FAOSTAT: Trade: Crops and livestock products. Accessed on 15 July 2026.
> https://bulks-faostat.fao.org/production/Trade_CropsLivestock_E_All_Data_(Normalized).zip
> Licence: CC-BY-4.0.
