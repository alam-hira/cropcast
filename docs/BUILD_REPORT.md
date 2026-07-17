# Build report

What was built, the real headline numbers, where the build deviated from the spec and why,
and a 60-second interview pitch. Every number here is copied from the generated
[`reports/results.md`](../reports/results.md) (run of 2026-07-17) — nothing is hand-typed
from memory.

> **Numbers updated 2026-07-17.** The logic review (`docs/REVIEW_LOGIC.md`) found nine
> non-country areas — the "China" roll-up over its four reporting economies, a second derived
> China series, and seven dissolved states — inside what was reported as "207 countries". They
> are now excluded, the pipeline was re-run on the same 2026-07-15 snapshot, and every number
> below comes from that new report. The panel is 198 countries; the conclusions are unchanged.

## What was built

An evaluation-first rebuild of a 2024 MSc forecasting project, as ten ordered modules behind
a three-command CLI (`fetch` / `run` / `report`), with a fully offline test suite and a green
quality gate (ruff + mypy + pytest at 100% line/branch coverage on `src/`). The pipeline
fetches FAOSTAT bulk data under CC BY 4.0, builds a leakage-free country-year panel of
agricultural export value, backtests three scikit-learn models and two naïve baselines with
rolling-origin cross-validation in log-growth space, and scores every model per country
against persistence. See [`WALKTHROUGH.md`](WALKTHROUGH.md) for the module-by-module tour and
[`POSTMORTEM.md`](POSTMORTEM.md) for the 2024 failures each mechanism prevents.

## The data actually used (from the real run)

- **Target:** FAOSTAT TCL, element *Export value*, item *Crops and livestock products*
  (code 1882) — the FAOSTAT-provided total-agriculture aggregate, in 1000 US$.
- **Snapshot window:** **1961–2024** (FAOSTAT trade data reaches back to 1961; the spec
  expected ≈1991–2023 — the actual range is discovered and reported, as designed).
- **Panel:** **198 countries** entered the panel, out of 202 considered; **4** excluded for
  fewer than 12 valid years, **68** FAOSTAT regional/economic-group aggregates removed, and
  **13** nested/dissolved non-country areas removed (the "China" roll-up and its derived
  twin, seven dissolved states, and four EU "excluding intra-trade" aggregates — see
  [`REVIEW_LOGIC.md`](REVIEW_LOGIC.md)).
- **Observations:** **11,427** valid export-value observations; **0** missing and **123**
  non-positive values excluded and counted (never imputed).
- **Accessed:** 15 July 2026. SHA-256 of each file recorded in
  [`DATA_SOURCES.md`](DATA_SOURCES.md).

## Headline numbers

**The designated headline (spec §4.6): horizon 3, FULL features, gradient boosting vs
persistence — median RelMAE 0.959, win rate 56.4% (188 countries).**

But the honest, more interesting result is that **the simplest learnable model wins**:

| Model (horizon 3) | AR median RelMAE (win rate) | FULL median RelMAE (win rate) |
|---|---|---|
| persistence (baseline) | 1.000 (0.0%) | 1.000 (0.0%) |
| drift | 1.182 (35.9%) | 1.164 (37.2%) |
| **ridge** | **0.805 (71.2%)** | **0.808 (71.3%)** |
| gradient boosting | 0.896 (60.6%) | 0.959 (56.4%) |
| mlp | 0.842 (69.7%) | 0.830 (68.1%) |

(RelMAE < 1.0 = beats "copy the old value"; the full 30-row table is in `reports/results.md`.)

### What the numbers say

1. **Machine learning beats persistence — modestly, and more as the horizon grows.** At one
   year persistence is nearly unbeatable (best model ≈ 0.92); at three years the best model
   (**Ridge**) cuts median error by ~19% (RelMAE 0.808) and wins in **71%** of countries.
2. **Simpler is better.** Plain Ridge regression beats gradient boosting outright and edges the
   MLP. The neural network — the original project's centrepiece — is *not* the winner. That is
   exactly why this rebuild uses scikit-learn and no TensorFlow.
3. **The trend-following baseline hurts.** Drift (extrapolate the recent trend) is *worse* than
   persistence at every horizon — a useful reminder that a fancier baseline is not a better one.
4. **The agronomic covariates add essentially nothing.** FULL (with production-index and
   pesticide log-growths) tracks AR (export history alone) almost exactly — e.g. Ridge at h=3
   is 0.805 (AR) vs 0.808 (FULL). The built-in ablation answers its own question: a country's
   own recent export history carries the signal.
5. **The 2020 COVID shock is unpredictable three years out — and the report shows it rather
   than hiding it.** Pooled RelMAE by target year for the headline model at h=3: **2020 = 1.945**
   (far worse than persistence), then 0.679 / 0.766 / 0.698 / 0.906 for 2021–2024. Averaging
   would have buried this; the per-year breakdown surfaces it.
6. **Every constructed test pair reconciles** (constructed = evaluated + exclusions) for all 30
   model × horizon × feature-set combinations — or the run would have failed.

## Deviations from the spec, and why

- **Snapshot window 1961–2024, not ≈1991–2023.** FAOSTAT's trade series starts in 1961. The
  spec anticipated this ("the actual range is discovered and reported"); more history simply
  means larger training sets.
- **Real FAOSTAT names differed from the placeholder guesses.** The element is *Export value*
  (lower-case v) and the aggregate item is *Crops and livestock products* (1882), not
  "Agricultural products, total". Discovered at first real run and recorded in
  [`DECISIONS.md`](DECISIONS.md); no per-item summing was needed, so the halt condition did not
  fire.
- **Designated headline model is not the best model.** The spec fixes the headline as gradient
  boosting; the data says Ridge is better. Both are reported faithfully — the point of the
  project is to report what is true, not to flatter a chosen model.
- **Country counts vary by feature set.** AR scores 198 countries and FULL 188: some
  countries lack the covariate coverage FULL requires, and a few panel countries have no test
  pair at the recent origins. All accounted for in the reconciliation.
- **The panel filter is a deny-list, not a rule.** FAOSTAT's `Area Code >= 5000` convention
  does not catch the roll-ups and dissolved states nested below it, and the bulk file carries
  no flag that does. Thirteen such areas are excluded by an explicit, commented list of area
  codes (`panel.py`), which is auditable but would not catch a *newly added* nested area.
  Recorded in `DECISIONS.md` (2026-07-17).
- **Tooling:** a cross-platform `tasks.py` runner backs `make check` (make/uv aren't installed
  on the Windows dev machine), and mypy targets 3.12 (numpy's stubs need PEP 695 parsing).
  Both recorded in `DECISIONS.md`; the code still runs on the declared 3.11 floor.

## 60-second interview pitch

> My MSc coursework forecast countries' agricultural export values with a neural network and
> scored **R² = −0.30** — worse than guessing the mean — because the pipeline quietly rewrote
> its own test labels, imputed the target it was predicting, and never compared itself to a
> baseline. I rebuilt it as **CropCast**: FAOSTAT trade data under CC BY 4.0, a leakage-free
> **rolling-origin** backtest over **198 countries**, scored **per country** against a naïve
> persistence forecast in **log-growth space** so large and small economies count equally.
> The honest finding is that machine learning *does* beat "copy last year's value," but
> modestly: the best model — plain **Ridge regression** — cuts median error about **19% at a
> three-year horizon** and wins in **71%** of countries, while at one year persistence is
> nearly unbeatable. The neural net isn't the winner; the simplest model is — which is exactly
> why the rebuild uses scikit-learn, not TensorFlow. The agronomic covariates add nothing over
> a country's own history, and the 2020 COVID trade shock is unpredictable three years out —
> the per-year breakdown shows it instead of averaging it away. Everything is enforced by
> tests: a leakage tripwire, read-only targets, and a reconciliation that fails the run if a
> single data point goes unaccounted for.
