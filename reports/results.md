# CropCast — Results

_Generated: 2026-07-15T19:15:33+00:00. FAOSTAT data accessed 15 July 2026._

## Data

- Target item: **Crops and livestock products**
- Panel window: **1961–2024**
- Countries in panel: **207** (of 215 considered; 8 excluded for < 12 valid years, 68 regional aggregates removed)
- Valid observations in panel: **11760** (excluded: 0 missing, 123 nonpositive)

## Headline

At horizon **3**, feature set **FULL**, **gradient_boosting** vs **persistence**:

- Median RelMAE: **0.946**
- Win rate (share of countries beaten): **59.8%**
- Countries scored: **189**

_RelMAE < 1.0 means the model beat persistence ('copy the old value'); = 1.0 ties it; > 1.0 is worse._

## Results by model × horizon × feature set

| Feature set | Horizon | Model | Median RelMAE | Win rate | Countries |
|---|---|---|---|---|---|
| AR | 1 | persistence | 1.000 | 0.0% | 200 |
| AR | 1 | drift | 1.157 | 33.5% | 200 |
| AR | 1 | ridge | 0.927 | 66.5% | 200 |
| AR | 1 | gradient_boosting | 0.944 | 58.5% | 200 |
| AR | 1 | mlp | 0.987 | 54.5% | 200 |
| AR | 2 | persistence | 1.000 | 0.0% | 200 |
| AR | 2 | drift | 1.215 | 32.0% | 200 |
| AR | 2 | ridge | 0.906 | 72.5% | 200 |
| AR | 2 | gradient_boosting | 0.927 | 61.5% | 200 |
| AR | 2 | mlp | 0.919 | 64.5% | 200 |
| AR | 3 | persistence | 1.000 | 0.0% | 200 |
| AR | 3 | drift | 1.175 | 36.0% | 200 |
| AR | 3 | ridge | 0.806 | 71.5% | 200 |
| AR | 3 | gradient_boosting | 0.915 | 61.5% | 200 |
| AR | 3 | mlp | 0.852 | 68.5% | 200 |
| FULL | 1 | persistence | 1.000 | 0.0% | 189 |
| FULL | 1 | drift | 1.152 | 34.4% | 189 |
| FULL | 1 | ridge | 0.919 | 65.6% | 189 |
| FULL | 1 | gradient_boosting | 1.022 | 47.1% | 189 |
| FULL | 1 | mlp | 0.941 | 61.9% | 189 |
| FULL | 2 | persistence | 1.000 | 0.0% | 189 |
| FULL | 2 | drift | 1.174 | 33.3% | 189 |
| FULL | 2 | ridge | 0.895 | 72.0% | 189 |
| FULL | 2 | gradient_boosting | 0.994 | 51.3% | 189 |
| FULL | 2 | mlp | 0.903 | 64.6% | 189 |
| FULL | 3 | persistence | 1.000 | 0.0% | 189 |
| FULL | 3 | drift | 1.164 | 37.0% | 189 |
| FULL | 3 | ridge | 0.807 | 71.4% | 189 |
| FULL | 3 | gradient_boosting | 0.946 | 59.8% | 189 |
| FULL | 3 | mlp | 0.815 | 67.2% | 189 |

## Per-target-year breakdown (headline model)

Pooled RelMAE by target year for **gradient_boosting** (FULL, horizon 3):

| Target year | Pooled RelMAE | Pairs |
|---|---|---|
| 2020 | 1.849 | 188 |
| 2021 | 0.625 | 189 |
| 2022 | 0.692 | 189 |
| 2023 | 0.679 | 189 |
| 2024 | 0.805 | 188 |

## Reconciliation

Every constructed test pair is accounted for: constructed = evaluated + exclusions.

| Feature set | Horizon | Model | Constructed | Evaluated | Exclusions |
|---|---|---|---|---|---|
| AR | 1 | persistence | 999 | 999 | none |
| AR | 1 | drift | 999 | 999 | none |
| AR | 1 | ridge | 999 | 999 | none |
| AR | 1 | gradient_boosting | 999 | 999 | none |
| AR | 1 | mlp | 999 | 999 | none |
| AR | 2 | persistence | 999 | 999 | none |
| AR | 2 | drift | 999 | 999 | none |
| AR | 2 | ridge | 999 | 999 | none |
| AR | 2 | gradient_boosting | 999 | 999 | none |
| AR | 2 | mlp | 999 | 999 | none |
| AR | 3 | persistence | 998 | 998 | none |
| AR | 3 | drift | 998 | 998 | none |
| AR | 3 | ridge | 998 | 998 | none |
| AR | 3 | gradient_boosting | 998 | 998 | none |
| AR | 3 | mlp | 998 | 998 | none |
| FULL | 1 | persistence | 943 | 943 | none |
| FULL | 1 | drift | 943 | 943 | none |
| FULL | 1 | ridge | 943 | 943 | none |
| FULL | 1 | gradient_boosting | 943 | 943 | none |
| FULL | 1 | mlp | 943 | 943 | none |
| FULL | 2 | persistence | 944 | 944 | none |
| FULL | 2 | drift | 944 | 944 | none |
| FULL | 2 | ridge | 944 | 944 | none |
| FULL | 2 | gradient_boosting | 944 | 944 | none |
| FULL | 2 | mlp | 944 | 944 | none |
| FULL | 3 | persistence | 943 | 943 | none |
| FULL | 3 | drift | 943 | 943 | none |
| FULL | 3 | ridge | 943 | 943 | none |
| FULL | 3 | gradient_boosting | 943 | 943 | none |
| FULL | 3 | mlp | 943 | 943 | none |

## Data attribution (FAOSTAT, CC BY 4.0)

- FAO. 2025. FAOSTAT: Trade: Crops and livestock products. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Trade_CropsLivestock_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.
- FAO. 2026. FAOSTAT: Production: Production Indices. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Production_Indices_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.
- FAO. 2025. FAOSTAT: Land, Inputs and Sustainability: Pesticides Use. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Inputs_Pesticides_Use_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.

## Files

- Per-country scores: `results_by_country.csv`
- Charts: `median_relmae_by_horizon.png`, `pooled_relmae_by_year.png`

