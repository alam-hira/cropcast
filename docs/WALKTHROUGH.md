# Walkthrough: how CropCast works, module by module

This is the plain-English tour of the codebase, written so someone learning the methods can
follow the whole system from raw download to final report. Read it top to bottom; each module
does one job and hands off to the next.

## The one-paragraph version

CropCast forecasts a country's agricultural **export value** a few years ahead and asks one
honest question: *does machine learning actually beat "copy last year's value"?* It downloads
FAOSTAT data, turns it into a clean country-year panel, builds leakage-free training examples
in **log-growth space** (so big and small economies count equally), backtests with a
**rolling origin** (repeatedly pretending "today" is a past year), and scores every model
against a naïve **persistence** baseline. Every excluded data point is counted; every number
in the report is generated, not hand-typed.

## The data flow

```
fetch → load → panel → features → models → evaluate → report
 (net)  (csv)  (gate)  (pairs)   (fit)   (backtest)  (md/csv/png)
```

`cli.py` wires these together into three commands: `fetch`, `run`, `report`.

---

## `config.py` — one immutable, validated settings object

Everything tunable lives in a frozen pydantic `Settings`: the three FAOSTAT domains (with
their verified bulk URLs), the cache directory, the forecast horizons `{1, 2, 3}`, the
completeness gate (`min_valid_years = 12`), and the rolling-origin counts. Invalid settings
fail at construction (e.g. a horizon of 0, or two "target" domains), so nothing downstream has
to defend against a bad config. `Settings.from_env()` lets any field be overridden with a
`CROPCAST_*` environment variable, which keeps runs reproducible.

## `exceptions.py` — named failures, so crashes point at their cause

A small family under `CropCastError`: `DataFetchError`, `SchemaValidationError`,
`AggregateItemNotFoundError`, `CompletenessError`, `DegenerateEvaluationError`,
`ReconciliationError`. The project's rule is *fail loud, never fabricate*, and these are how it
is enforced: when something is wrong, the code raises a named exception rather than guessing.

## `fetch.py` — download the bulk files, once, and prove what you got

Streams each domain's ZIP to the cache in 1 MiB chunks (so the ~265 MB trade file never sits
in memory), verifies it is a real, non-empty ZIP, computes its SHA-256, and writes a
`*.meta.json` provenance sidecar next to it. Downloads go to a `.part` temp file and are only
moved into place once verified, so a broken download can never masquerade as good data. A
cached file is trusted on a size match; `cached_artifacts()` reads the cache without any
network, which is what lets `run` and the whole test suite stay offline.

## `load.py` — read the CSVs into a validated, typed table

FAOSTAT ships each domain as a "normalized" CSV inside the ZIP (columns Area / Item / Element /
Year / Unit / Value). The loader reads it in 500k-row chunks — with an optional element filter
so we can pull just "Export Value" out of the 17-million-row trade file — and validates as it
goes: required columns present, Area/Item/Element non-blank, Year an integer, Value either
blank (= missing) or a real number. Anything malformed raises `SchemaValidationError` **naming
the offending row**. A blank value becomes `NaN` (genuinely missing) and is carried forward for
the panel to exclude — it is never imputed here. Validation is vectorized in pandas because
per-row pydantic over 17M rows would be hopelessly slow.

## `panel.py` — build the country-year target and apply the gates

This turns raw trade rows into the clean panel everything else uses:

1. **Pick the target series.** Keep the "Export Value" element for the *total-agriculture
   aggregate item*, discovered by name. If FAOSTAT has no such aggregate, the build **halts**
   (`AggregateItemNotFoundError`) rather than summing incompatible per-crop rows — a real
   mistake of the 2024 project.
2. **Keep only countries — in two stages.** FAOSTAT mixes in regional and economic-group
   aggregates ("World", "Africa", "European Union"), which sit at Area Code ≥ 5000. But that
   rule alone is not enough: FAOSTAT also nests non-countries *below* the cut — the "China"
   total (which is exactly mainland + Taiwan + Hong Kong + Macao, all four of which are also
   reported) and dissolved states like the USSR. Both groups are removed and counted
   separately, so the analysis is genuinely per-country and no economy is counted twice.
3. **Validity.** An observation is valid only if its value exists and is > 0 (log-growth is
   undefined at zero). Missing and non-positive values are excluded and counted by reason.
4. **Completeness gate.** A country enters the panel only with at least 12 valid years;
   excluded countries are counted, not filled in.

Crucially, `PanelReport` puts every observation into exactly one bucket and
`PanelReport.check()` raises `ReconciliationError` unless the buckets sum to the total — the
counts must balance.

## `features.py` — turn the panel into leakage-free training pairs

A *pair* is one example: features you could observe at an origin year `t`, and a target = what
happened `h` years later. Everything is in **log-growth space**:

- **Target:** `g = ln X(t+h) − ln X(t)`.
- **AR features:** the three most recent 1-year export log-growths (`a1, a2, a3`).
- **FULL features:** AR plus the same three lags for the production index and pesticide use
  (9 features). Comparing AR vs FULL is the built-in ablation — *do the agronomic covariates
  add anything over the country's own history?*

For each candidate origin, a pair is kept only if **every** value it needs is valid; otherwise
it is excluded under exactly one named reason (missing target, missing base, missing AR lag,
missing/nonpositive covariate). `constructed = valid + Σ exclusions`, checked, or the run
fails. No value is ever imputed.

## `models.py` — five interchangeable forecasters behind one interface

Every forecaster implements the same tiny `Forecaster` protocol (`fit`, `predict_growth`) and
works in growth space:

- **Persistence** — forecast no change (`ĝ = 0`). The ruler everything else is measured against.
- **Drift** — `ĝ = h × mean(a1, a2, a3)`: assume the recent trend continues.
- **Ridge, gradient boosting, MLP** — pooled scikit-learn models with fixed, documented
  hyperparameters (no tuning). The scaler lives *inside* the Ridge pipeline so it is fit only
  on training data. `growth_to_level` converts a growth forecast back to dollars
  (`X̂ = X(t) · exp(ĝ)`).

## `evaluate.py` — the honest backtest and the scale-aware score

**Rolling origin:** for each horizon, take the last few years `T` as forecast origins. At each
`T`, train only on pairs whose target year is `≤ T` (fully observed by then) and test on pairs
originating at `T` (their target is still in the future). This split is leakage-free *by
construction*, and a tripwire test checks that no training pair's target year exceeds its
origin. Too few origins raises `DegenerateEvaluationError`.

**Scoring:** per country, `RelMAE = Σ|model − actual| / Σ|persistence − actual|` in dollars.
**Below 1.0 means the model beat persistence for that country.** A constant series (zero
persistence error) has no denominator and is excluded and counted. The headline aggregates are
the **median RelMAE** and the **win rate** (share of countries beaten), plus a pooled
per-target-year breakdown. Every test pair reconciles (evaluated + exclusions = constructed) or
the run fails.

## `report.py` — turn results into a report you can trust

Renders a deterministic `results.md` (median RelMAE, win rate, country count, per-year
breakdown, and an exact reconciliation line for every model × horizon × feature set), a full
per-country CSV, and two charts. Timestamps are injected rather than read from the clock, so
the output is reproducible and a golden test can check it byte-for-byte. Because the report is
generated, the README's numbers can be copied straight from it — code and prose cannot drift.

## `cli.py` — the three commands

- `cropcast fetch` — download the bulk data (the only step that touches the network).
- `cropcast run` — load cached data, build the panel and features, evaluate, and write an
  inspectable JSON run-state into the cache.
- `cropcast report` — render `reports/` from that run-state.

Splitting `run` (compute) from `report` (render) means the report can be regenerated without
re-running the evaluation, and it is why the whole CLI can be tested offline.

---

## How it is tested

The suite is **fully offline** — no test touches the network. Synthetic FAOSTAT-schema data is
generated in code (`tests/synthetic.py`), with values chosen so growths, gates, and metrics are
**hand-computable**. The important guarantees are pinned by golden and tripwire tests: exact
log-growths to 1e-12, hand-counted exclusion reasons, `RelMAE = 1.0` when the "model" is
persistence, the leakage tripwire, the reconciliation errors, and a byte-stable report. The
single quality gate — `python tasks.py check` (or `make check`) — runs ruff, mypy, and pytest
with a coverage floor, identically on Windows and in CI.

## How to run it for real

```bash
cropcast fetch     # downloads ~280 MB once, cached outside the repo
cropcast run       # builds the panel, backtests, scores (offline after fetch)
cropcast report    # writes reports/results.md, the CSV, and the charts
```
