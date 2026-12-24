# The 2024 coursework

CropCast is a rebuild of a 2024 MSc coursework project that forecast countries' agricultural
export values three years ahead with a per-country neural network. That project scored
R² = −0.30. This folder holds its original code and results, so the problems described in
[`docs/POSTMORTEM.md`](../../docs/POSTMORTEM.md) can be checked against the code itself.

| File | What it is |
|---|---|
| [`notebook_code.py`](notebook_code.py) | The notebook's code and notes, in their original order |
| [`results.csv`](results.csv) | Predicted and actual values for 198 countries, test rows for 2016–2019 (792 rows), in thousands of US dollars. Each row's target is the export value three years after its year |

The code is kept as a record. It is not part of CropCast and is not run or tested.

## Where each problem sits in the code

| Postmortem finding | Code |
|---|---|
| 1. Outlier "means" overwrote real values, including test labels | [L875–883](notebook_code.py#L875-L883): any value with \|z\| > 2 is replaced with the mean of that column's other values, for every column including `Total Export Value After 3 Years` (the label), across all countries at once |
| 2. Zeros became NaN and were kNN-imputed, including the target | [L827](notebook_code.py#L827) and [L837–841](notebook_code.py#L837-L841): `KNNImputer(n_neighbors=3)` fit on the whole table |
| 3. Feature selection used the whole dataset | [L1033–1054](notebook_code.py#L1033-L1054): features kept if their correlation with the label, over all countries and years, rounds to at least 0.4 |
| 5. Deep nets trained on ~12 rows per country | [L1096–1098](notebook_code.py#L1096-L1098) and [L1125](notebook_code.py#L1125): a chronological 80/20 split per country, split again for validation, then `batch_size=32` |
| The headline score | [L1201](notebook_code.py#L1201): one R² over all countries' test rows pooled together |

Finding 4, the missing baseline, is an absence: no line compares the model with a naive
forecast.

## What the results show

The "Original Values" column is what each prediction was scored against: the export value
three years after the row's year, so the 2016–2019 rows target 2019–2022. Two values repeat
far more than real export figures would:

- **3,476,399.758** appears in 58 of 792 rows (7.3%), covering 19 country entries (China and
  China, mainland are listed separately), among them the United States, China, Brazil,
  Germany, India, and France. All four of Brazil's rows have this one number as their target.
- **6,623,488.766** appears in 7 more rows, for Serbia and Montenegro, and Sudan (former).
  Neither country existed by the target years, so these targets were filled in rather than
  reported.

These two values alone account for 65 of 792 test rows (8.2%). They are not the only
filled-in targets: Serbia and Montenegro's 2016 row, for example, targets 30,005,841.3 for 2019.
To check:

```python
import pandas as pd

df = pd.read_csv("legacy/2024-coursework/results.csv")
counts = df["Original Values"].value_counts()
print(counts.head(2))
for value in counts.index[:2]:
    print(value, sorted(df.loc[df["Original Values"] == value, "Country"].unique()))
```

## Data used

The notebook read nine FAOSTAT datasets, downloaded in February 2024. FAOSTAT revises past
figures, so a download today will not match them exactly.

| Domain code | FAOSTAT domain | Used for |
|---|---|---|
| [TCL](https://www.fao.org/faostat/en/#data/TCL) | Trade: Crops and livestock products | `Total Export Value`, and the 3-years-ahead label |
| [QCL](https://www.fao.org/faostat/en/#data/QCL) | Production: Crops and livestock products | `Total Yield` |
| [FBS](https://www.fao.org/faostat/en/#data/FBS) | Food Balances (2010-) | `Total Quantity` |
| [RP](https://www.fao.org/faostat/en/#data/RP) | Pesticides Use | `Pesticides (total)` |
| [CP](https://www.fao.org/faostat/en/#data/CP) | Consumer Price Indices | Candidate feature, not selected |
| [OEA](https://www.fao.org/faostat/en/#data/OEA) | Employment Indicators: Agriculture | Candidate feature, not selected |
| [FDI](https://www.fao.org/faostat/en/#data/FDI) | Foreign Direct Investment (FDI) | Candidate feature, not selected |
| [RL](https://www.fao.org/faostat/en/#data/RL) | Land Use | Candidate feature, not selected |
| [ET](https://www.fao.org/faostat/en/#data/ET) | Temperature change on land | Candidate feature, not selected |

`results.csv` contains export values derived from FAOSTAT and modified by the notebook as
described above:

> FAO. 2024. FAOSTAT: Trade: Crops and livestock products. Accessed on 22 February 2024.
> https://www.fao.org/faostat/en/#data/TCL. Licence: CC-BY-4.0.
