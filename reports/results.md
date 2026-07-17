# CropCast — Results

_Generated: 2026-07-17T08:02:17+00:00. FAOSTAT data accessed 15 July 2026._

## Data

- Target item: **Crops and livestock products**
- Panel window: **1961–2024**
- Countries in panel: **198** (of 202 considered; 4 excluded for < 12 valid years, 68 regional aggregates and 13 nested/dissolved non-country areas removed)
- Valid observations in panel: **11427** (excluded: 0 missing, 123 nonpositive)

## Headline

At horizon **3**, feature set **FULL**, **gradient_boosting** vs **persistence**:

- Median RelMAE: **0.959**
- Win rate (share of countries beaten): **56.4%**
- Countries scored: **188**

_RelMAE < 1.0 means the model beat persistence ('copy the old value'); = 1.0 ties it; > 1.0 is worse._

## Results by model × horizon × feature set

| Feature set | Horizon | Model | Median RelMAE | Win rate | Countries |
|---|---|---|---|---|---|
| AR | 1 | persistence | 1.000 | 0.0% | 198 |
| AR | 1 | drift | 1.159 | 32.8% | 198 |
| AR | 1 | ridge | 0.933 | 66.2% | 198 |
| AR | 1 | gradient_boosting | 0.950 | 64.6% | 198 |
| AR | 1 | mlp | 0.967 | 58.6% | 198 |
| AR | 2 | persistence | 1.000 | 0.0% | 198 |
| AR | 2 | drift | 1.230 | 31.3% | 198 |
| AR | 2 | ridge | 0.907 | 71.7% | 198 |
| AR | 2 | gradient_boosting | 0.931 | 61.6% | 198 |
| AR | 2 | mlp | 0.929 | 65.2% | 198 |
| AR | 3 | persistence | 1.000 | 0.0% | 198 |
| AR | 3 | drift | 1.182 | 35.9% | 198 |
| AR | 3 | ridge | 0.805 | 71.2% | 198 |
| AR | 3 | gradient_boosting | 0.896 | 60.6% | 198 |
| AR | 3 | mlp | 0.842 | 69.7% | 198 |
| FULL | 1 | persistence | 1.000 | 0.0% | 188 |
| FULL | 1 | drift | 1.153 | 34.0% | 188 |
| FULL | 1 | ridge | 0.921 | 65.4% | 188 |
| FULL | 1 | gradient_boosting | 1.034 | 46.3% | 188 |
| FULL | 1 | mlp | 0.949 | 64.9% | 188 |
| FULL | 2 | persistence | 1.000 | 0.0% | 188 |
| FULL | 2 | drift | 1.186 | 33.0% | 188 |
| FULL | 2 | ridge | 0.897 | 71.8% | 188 |
| FULL | 2 | gradient_boosting | 1.000 | 50.0% | 188 |
| FULL | 2 | mlp | 0.910 | 65.4% | 188 |
| FULL | 3 | persistence | 1.000 | 0.0% | 188 |
| FULL | 3 | drift | 1.164 | 37.2% | 188 |
| FULL | 3 | ridge | 0.808 | 71.3% | 188 |
| FULL | 3 | gradient_boosting | 0.959 | 56.4% | 188 |
| FULL | 3 | mlp | 0.830 | 68.1% | 188 |

## Per-target-year breakdown (headline model)

Pooled RelMAE by target year for **gradient_boosting** (FULL, horizon 3):

| Target year | Pooled RelMAE | Pairs |
|---|---|---|
| 2020 | 1.945 | 187 |
| 2021 | 0.679 | 188 |
| 2022 | 0.766 | 188 |
| 2023 | 0.698 | 188 |
| 2024 | 0.906 | 187 |

## Reconciliation

Every constructed test pair is accounted for: constructed = evaluated + exclusions.

| Feature set | Horizon | Model | Constructed | Evaluated | Exclusions |
|---|---|---|---|---|---|
| AR | 1 | persistence | 989 | 989 | none |
| AR | 1 | drift | 989 | 989 | none |
| AR | 1 | ridge | 989 | 989 | none |
| AR | 1 | gradient_boosting | 989 | 989 | none |
| AR | 1 | mlp | 989 | 989 | none |
| AR | 2 | persistence | 989 | 989 | none |
| AR | 2 | drift | 989 | 989 | none |
| AR | 2 | ridge | 989 | 989 | none |
| AR | 2 | gradient_boosting | 989 | 989 | none |
| AR | 2 | mlp | 989 | 989 | none |
| AR | 3 | persistence | 988 | 988 | none |
| AR | 3 | drift | 988 | 988 | none |
| AR | 3 | ridge | 988 | 988 | none |
| AR | 3 | gradient_boosting | 988 | 988 | none |
| AR | 3 | mlp | 988 | 988 | none |
| FULL | 1 | persistence | 938 | 938 | none |
| FULL | 1 | drift | 938 | 938 | none |
| FULL | 1 | ridge | 938 | 938 | none |
| FULL | 1 | gradient_boosting | 938 | 938 | none |
| FULL | 1 | mlp | 938 | 938 | none |
| FULL | 2 | persistence | 939 | 939 | none |
| FULL | 2 | drift | 939 | 939 | none |
| FULL | 2 | ridge | 939 | 939 | none |
| FULL | 2 | gradient_boosting | 939 | 939 | none |
| FULL | 2 | mlp | 939 | 939 | none |
| FULL | 3 | persistence | 938 | 938 | none |
| FULL | 3 | drift | 938 | 938 | none |
| FULL | 3 | ridge | 938 | 938 | none |
| FULL | 3 | gradient_boosting | 938 | 938 | none |
| FULL | 3 | mlp | 938 | 938 | none |

## Data attribution (FAOSTAT, CC BY 4.0)

- FAO. 2025. FAOSTAT: Trade: Crops and livestock products. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Trade_CropsLivestock_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.
- FAO. 2026. FAOSTAT: Production: Production Indices. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Production_Indices_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.
- FAO. 2025. FAOSTAT: Land, Inputs and Sustainability: Pesticides Use. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Inputs_Pesticides_Use_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.

## Files

- Per-country scores: `results_by_country.csv` (FAO attribution in `#` comment lines at the top — read with e.g. `pandas.read_csv(..., comment="#")`)
- Charts: `median_relmae_by_horizon.png`, `pooled_relmae_by_year.png`

