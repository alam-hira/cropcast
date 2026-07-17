# CropCast — Results

_Generated: 2026-07-15T00:00:00Z. FAOSTAT data accessed 15 July 2026._

## Data

- Target item: **Agricultural Products, Total**
- Panel window: **2000–2020**
- Countries in panel: **2** (of 3 considered; 1 excluded for < 12 valid years, 1 regional aggregates and 0 nested/dissolved non-country areas removed)
- Valid observations in panel: **42** (excluded: 2 missing, 1 nonpositive)

## Headline

At horizon **3**, feature set **AR**, **drift** vs **persistence**:

- Median RelMAE: **0.000**
- Win rate (share of countries beaten): **100.0%**
- Countries scored: **2**

_RelMAE < 1.0 means the model beat persistence ('copy the old value'); = 1.0 ties it; > 1.0 is worse._

## Results by model × horizon × feature set

| Feature set | Horizon | Model | Median RelMAE | Win rate | Countries |
|---|---|---|---|---|---|
| AR | 1 | persistence | 1.000 | 0.0% | 2 |
| AR | 1 | drift | 0.000 | 100.0% | 2 |
| AR | 2 | persistence | 1.000 | 0.0% | 2 |
| AR | 2 | drift | 0.000 | 100.0% | 2 |
| AR | 3 | persistence | 1.000 | 0.0% | 2 |
| AR | 3 | drift | 0.000 | 100.0% | 2 |

## Per-target-year breakdown (headline model)

Pooled RelMAE by target year for **drift** (AR, horizon 3):

| Target year | Pooled RelMAE | Pairs |
|---|---|---|
| 2016 | 0.000 | 2 |
| 2017 | 0.000 | 2 |
| 2018 | 0.000 | 2 |
| 2019 | 0.000 | 2 |
| 2020 | 0.000 | 2 |

## Reconciliation

Every constructed test pair is accounted for: constructed = evaluated + exclusions.

| Feature set | Horizon | Model | Constructed | Evaluated | Exclusions |
|---|---|---|---|---|---|
| AR | 1 | persistence | 10 | 10 | none |
| AR | 1 | drift | 10 | 10 | none |
| AR | 2 | persistence | 10 | 10 | none |
| AR | 2 | drift | 10 | 10 | none |
| AR | 3 | persistence | 10 | 10 | none |
| AR | 3 | drift | 10 | 10 | none |

## Data attribution (FAOSTAT, CC BY 4.0)

- FAO. 2025. FAOSTAT: Trade: Crops and livestock products. Accessed on 15 July 2026. https://example/tcl.zip Licence: CC-BY-4.0.
- FAO. 2026. FAOSTAT: Production: Production Indices. Accessed on 15 July 2026. https://example/qi.zip Licence: CC-BY-4.0.

## Files

- Per-country scores: `results_by_country.csv` (FAO attribution in `#` comment lines at the top — read with e.g. `pandas.read_csv(..., comment="#")`)
- Charts: `median_relmae_by_horizon.png`, `pooled_relmae_by_year.png`

