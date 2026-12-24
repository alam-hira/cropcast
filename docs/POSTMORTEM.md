# Postmortem: the 2024 coursework, finding by finding

The 2024 MSc coursework forecast national agricultural export values three years ahead with
a per-country neural network. It reported **R² = −0.30** — worse than predicting the mean.
That number was, if anything, generous: the pipeline quietly rewrote its own test labels,
imputed the target it was trying to predict, and never compared itself to a naïve forecast,
so it had no way to know it was failing.

This document is forensic, not self-flagellating. Each finding states plainly what the old
code did (the original code and its results are archived in
[`legacy/2024-coursework/`](../legacy/2024-coursework/), with each finding mapped to its lines),
why it invalidates the result, and the specific mechanism in
CropCast that makes the same mistake impossible. The through-line: **you cannot trust a
model you cannot honestly measure.**

---

## 1. Outlier "means" overwrote real values — including in the test labels

**What it did.** Large economies were treated as outliers and their export values replaced
with a column mean — and this substitution ran over the whole dataset, so it also rewrote
values that later became **test labels**. Roughly 8% of the evaluation targets were no
longer real data.

**Why it's fatal.** A model is being scored against numbers the pipeline invented. Any
metric computed on fabricated targets is meaningless, and "predicting" a value that has been
flattened toward the mean is trivially easy — the score is measuring the corruption, not the
model.

**The fix in CropCast.** The target is **never modified, anywhere**. Export values enter the
panel exactly as fetched; a value is either valid (present and > 0) or it is excluded and
counted (`panel.py`). There is no mean substitution, no outlier "correction," no writing into
a target column. Working in log-growth space (`features.py`) makes scale differences a
non-problem, so there is no motive to flatten large economies in the first place.

---

## 2. Zeros became NaN, then were kNN-imputed — including the target

**What it did.** Zero values were reinterpreted as missing, then filled by k-nearest-
neighbours imputation. The target variable was imputed the same way, so the model was partly
trained and tested on **manufactured targets** inferred from other countries.

**Why it's fatal.** Imputing the target leaks information and, again, scores the model
against invented numbers. kNN imputation across countries also smuggles other countries'
values into a supposedly per-country prediction.

**The fix in CropCast.** **No imputation exists in the pipeline** — there is no code path
that fills a missing value. Missing and non-positive observations are excluded and counted by
reason (`panel.py`, `features.py`); a pair is built only if *every* raw value it needs is
valid. Zero is treated honestly: log-growth is undefined at zero, so zero/negative values are
dropped and tallied, never reinterpreted.

---

## 3. Feature selection used the whole dataset

**What it did.** The features to keep were chosen using statistics computed over the entire
dataset — training and test together — before the split.

**Why it's fatal.** This is leakage: the test set influenced which features the model saw, so
the backtest no longer estimates out-of-sample performance. The reported score is optimistic
by an unknown amount.

**The fix in CropCast.** The feature sets are **fixed in advance** (AR and FULL, `features.py`)
— nothing is selected from the data. Any statistic that *is* learned from data — for example
the `StandardScaler` means inside the Ridge pipeline — is fit **only on each rolling origin's
training pairs** (`models.py`, `evaluate.py`). A dedicated tripwire test asserts that no
training pair's target year can exceed its origin.

---

## 4. There was no baseline

**What it did.** The neural network's error was reported on its own, with nothing to compare
it to.

**Why it's fatal.** For a slow-moving annual series, "copy last year's value" (persistence) is
a strong forecast. Without it as a reference, an error number is uninterpretable — you cannot
tell whether the model learned anything or whether the task is simply hard. A baseline would
have revealed the R² = −0.30 for what it was immediately.

**The fix in CropCast.** **Baselines come before models.** Nothing is called a result until it
is compared with persistence. The headline metric *is* the comparison: a per-country
MASE-style RelMAE (`evaluate.py`) where < 1.0 means the model beat "copy the old value." Drift
is included as a second naïve reference. The finding — "does ML actually beat persistence,
and by how much?" — is the point of the whole project.

---

## 5. Deep networks trained on ~12 rows per country

**What it did.** A separate deep network was trained per country on roughly a dozen
observations, with a batch size larger than the training set itself.

**Why it's fatal.** A deep model cannot learn from ~12 examples; it memorises or diverges. A
batch larger than the data means every "epoch" is one noisy step. This is the clearest sign
the architecture was chosen without regard to the data available.

**The fix in CropCast.** One **pooled** model is trained across all countries (`models.py`),
turning ~190 short series into thousands of training pairs, with **per-country evaluation** so
each country is still judged on its own. Model choice matches the data: Ridge and gradient
boosting are the workhorses; the MLP is kept as a small, honestly-evaluated exhibit — the
original idea done right — not as the headline. The postmortem's own argument is why this repo
uses scikit-learn and **no** TensorFlow.

---

## 6. Metrics were pooled raw dollars, and MAPE read 101%

**What it did.** Errors were aggregated in raw US dollars across countries of wildly different
sizes, and a MAPE of ~101% was reported as if it were informative.

**Why it's fatal.** In raw dollars a single large economy dominates the error, so the metric
measures the USA and ignores Vanuatu. MAPE explodes when values are small or zero, which is
why 101% is not a meaningful "1% off" — it is an artefact of dividing by tiny denominators.

**The fix in CropCast.** Everything is **scale-aware**. The model works in log-growth space,
so an 8% change reads identically for large and small economies, and scoring uses a
**ratio** against persistence computed per country on identical points (`evaluate.py`).
Countries count equally; the aggregates reported are the *median* RelMAE and the *win rate*
(share of countries beaten), not a dollar total dominated by one economy. A per-target-year
breakdown keeps shock years (e.g. the 2020–21 COVID trade disruption) visible instead of
averaging them away.

---

## 7. Minor: incompatible units summed, and report/code mismatches

**What it did.** Per-crop quantities were summed across items with incompatible units to form
an aggregate, and several numbers in the write-up did not match what the code produced.

**Why it matters.** Summing tonnes of one commodity with tonnes of another (or across units)
produces a figure that means nothing. Report/code mismatches mean the reader cannot trust that
the stated numbers came from the stated pipeline.

**The fix in CropCast.** The target uses a **FAOSTAT-provided total-agriculture aggregate
item** in a single, consistent unit (Export Value, 1000 US$); if no such aggregate exists the
build **halts** rather than summing item rows (`panel.py`, `AggregateItemNotFoundError`). And
every number in the README and `docs/BUILD_REPORT.md` is **copied from the generated
`reports/results.md`** — nothing is hand-typed — so code and report cannot drift.

---

*Each of these is enforced by a test, not just a good intention: the leakage tripwire, the
"targets are read-only" construction, and the reconciliation checks that fail the run if a
single constructed pair goes unaccounted for.*
