# CropCast — Build Plan & Specification (v1)

*An evaluation-first rebuild of a 2024 MSc coursework project that forecast national agricultural export values with a neural network — and scored R² = −0.30 because it couldn't measure itself honestly. CropCast does the same task with leakage-free temporal validation, naïve baselines, and scale-aware metrics, and reports honestly on when machine learning beats "copy the old value."*

This is the canonical brief for the build, written to be handed to **Claude Code** as the source of truth and for **Hira** to read and follow. Every decision records its reasoning so it can be defended in an interview and adjusted sensibly.

**Decisions locked (do not relitigate; pressure-test details only):**
- Framing: one repo, results-first README with an honest postmortem of the 2024 version. The original notebook, report, and raw CSVs are **never committed** — the postmortem describes them.
- Stack: **scikit-learn only.** No TensorFlow (4–5k training rows do not justify it; the postmortem itself argues against deep nets here). No statsmodels in core (stretch only).
- Modelling unit: **one pooled global model** across all countries, with **per-country evaluation**. Per-country baselines provide the country-specific comparison.
- Horizons: **h ∈ {1, 2, 3}**, headline **h = 3** (faithful to the original task).
- Data: **FAOSTAT bulk downloads, fetched at runtime, cached locally, never committed.** Licence verified: FAO Statistical Database Terms of Use (fetched 2026-07-14) — CC BY 4.0 for FAOSTAT unless a dataset's own metadata says otherwise, mandated citation format, no-endorsement clause, third-party-data exception clause. Per-domain metadata check is build step 1.
- Name: `cropcast`. Licence for our code: MIT. Solo work; publication rights confirmed.

---

## 1. Purpose and definition of done

**The story (a version of this opens the README):** my MSc coursework built a per-country MLP to forecast agricultural export value three years ahead. It scored R² = −0.30 — worse than predicting the mean — and the notebook contained the classic failure modes: outliers (i.e., the large economies) overwritten with column means *including in the test labels*, zeros converted to missing and kNN-imputed *including the target*, feature selection computed on the full dataset, a deep network trained on ~12 rows per country, and no baseline to reveal any of it. CropCast is the rebuild: same task, done right, with the postmortem attached.

**Definition of done — all of:**
1. `cropcast fetch && cropcast run && cropcast report` executes end-to-end on a fresh machine with only free, keyless downloads.
2. The generated report contains, for every model × horizon: median relative MAE vs persistence, win rate (share of countries beaten), country count, per-target-year breakdown, and a full per-country CSV — with an exact reconciliation line (pairs constructed = pairs evaluated + exclusions by named reason).
3. Every number in the README comes from that generated report — nothing hand-typed from memory.
4. CI is green with **zero network access**: lint (ruff), format check, mypy, pytest with coverage ≥ 85% on `src/`.
5. No data file, notebook, or coursework artifact is committed; FAO attribution appears in NOTICE, README, and the generated report in FAO's mandated citation format.
6. README leads with the rebuild's results and includes the postmortem section; `docs/WALKTHROUGH.md` and `docs/BUILD_REPORT.md` exist with real numbers and the 60-second pitch.

**Explicitly out of scope (the light-tier cut):** no dashboard, web API, Docker, or plugin; no hyperparameter search; no per-country model zoo; no uncertainty intervals (stretch); no deflation of USD values (limitation, documented); covariates capped at two domains.

---

## 2. Guiding principles

1. **Baselines before models.** Nothing is called a result until it is compared with persistence. The headline metric is *relative to* the naïve forecast, so "we beat copy-the-old-value by X%" or "we didn't" is the finding either way.
2. **Fail loud, never fabricate.** Missing or invalid data raises named exceptions or is excluded *and counted* — never imputed, never replaced with a mean, never silently zero. The target variable is never modified under any circumstance.
3. **Leakage-free by construction, and by test.** All splits are temporal. Any statistic used in preprocessing (scaler means, etc.) is fit inside the training window of each rolling origin. A dedicated tripwire test asserts no training pair's target year can exceed its origin.
4. **Scale-aware everywhere.** Countries differ by orders of magnitude; the model works in log-growth space and evaluation uses ratios, so Vanuatu and the USA count equally.
5. **Reconciliation.** Every constructed pair is accounted for in the report: evaluated, or excluded with a named reason and a count. If the numbers don't add up, the run fails.
6. **Document, don't ask.** In autonomous build mode, judgement calls are made with sensible defaults and recorded in code comments, `docs/DECISIONS.md`, and the README — never by pausing to ask.

---

## 3. Data sources and licensing

**Verified already (2026-07-14, on the live FAO terms page):** all datasets in FAO's corporate statistical databases — FAOSTAT explicitly listed — are **CC BY 4.0** unless a specific dataset's metadata says otherwise. Conditions: (a) attribution in FAO's mandated format — `FAO. [year of last update]. [Database: Dataset]. [Accessed on DD Month YYYY]. [URL] Licence: CC-BY-4.0.`; (b) no use suggesting FAO endorsement or promoting a commercial product; (c) a **third-party exception clause** — some datasets embed data from providers with different terms, so each domain's own metadata must be checked. That per-domain check is build step 1 and the build halts if any chosen domain fails it.

**Domains (expected FAOSTAT codes — step 1 verifies each on the real page and records the actual bulk-download URL):**

| Role | Domain | Expected code | What we take |
|---|---|---|---|
| Target | Trade: Crops and Livestock products | `TCL` | Element *Export Value* (unit: 1000 US$), the total-agriculture **aggregate item** (discovery rule below) |
| Covariate | Production Indices | `QI` | Gross production index number (scale-free by design) |
| Covariate | Pesticides Use | `RP` | Item *Pesticides (total)*, element *Agricultural Use* |

**Aggregate-item discovery rule (autonomous default):** at first real run, list the aggregate items available in TCL for the Export Value element; choose the FAOSTAT-provided aggregate closest to "total agricultural products"; record the chosen item name and code in `docs/DATA_SOURCES.md`. If no such aggregate exists, **stop and report back** — do not silently sum item-level rows (the original's summing of per-crop yields across incompatible units is postmortem finding #7).

**Fetching:** the `fetch` module downloads each domain's "All Data (Normalized)" bulk ZIP over HTTPS to a local cache directory (default `~/.cache/cropcast/`, configurable), records URL, size, SHA-256, and access date to `docs/DATA_SOURCES.md`-compatible metadata, and never writes inside the repo. **Named cost:** the TCL bulk file is large (likely 100–300 MB); the first `make smoke` will take minutes on a normal connection. It is downloaded once and cached. CI never fetches anything.

**Snapshot honesty:** FAO revises historical figures. Results are tied to the recorded access date; the README says so, and CropCast makes no claim to reproduce the 2024 coursework's exact numbers — it compares *methods* on current data.

---

## 4. Exact definitions

Plain-English notes are inline the first time each concept appears.

### 4.1 Panel and validity

Let `X_c(t)` be the export value (1000 US$) of country `c` in calendar year `t`, from the chosen TCL aggregate item. A raw value is **valid** iff it exists in the fetched data and `X_c(t) > 0` (log-growth is undefined at zero; zero/negative values are excluded and counted, never patched). The panel window is all years present in the snapshot (expected ≈ 1991–2023; the actual range is discovered and reported).

**Completeness gate:** a country enters the panel iff it has ≥ 12 valid export-value years inside the window. Excluded countries are listed in the report with their counts. There is **no imputation anywhere in the pipeline.**

### 4.2 Pairs, features, targets

*A "pair" is one training/evaluation example: features observable at origin year `t`, target = what happened `h` years later.*

- **Target (log-growth):** `g_c(t,h) = ln X_c(t+h) − ln X_c(t)`. Working in growth space makes "exports grew ~8%" read identically for large and small economies — this is the scale fix.
- **AR feature set** (autoregressive — the country's own recent history): the three most recent 1-year log-growths of exports at origin `t`:
  `a1 = ln X_c(t) − ln X_c(t−1)`, `a2 = ln X_c(t−1) − ln X_c(t−2)`, `a3 = ln X_c(t−2) − ln X_c(t−3)`.
- **FULL feature set:** AR plus the same three 1-year log-growth lags for the production index and for pesticide use (9 features total). Comparing AR vs FULL is the built-in ablation: *do the agronomic covariates add anything over the country's own export history?*
- A pair `(c, t, h)` is **valid** iff every raw value its features and target require is valid. Invalid pairs are excluded and counted by reason (`missing_target`, `nonpositive_value`, `missing_covariate`, …).
- No country-identity feature in core (growth space already removes scale; ~190 dummies with ~15 observations each invite overfitting — recorded as a limitation and a stretch ablation).

### 4.3 Baselines (per country, from that country's own history)

- **Persistence** (*naïve*: "the forecast is the current value"): `ĝ = 0`, i.e. `X̂_c(t+h) = X_c(t)`.
- **Drift** (*"recent trend continues"*): `ĝ = h × mean(a1, a2, a3)` — the average of the last three observed 1-year log-growths, extended `h` years.

### 4.4 Models (pooled across all countries; fixed, documented hyperparameters; no tuning)

| Model | sklearn class | Fixed settings | Why it's here |
|---|---|---|---|
| Ridge | `Ridge(alpha=1.0)` in a `Pipeline` after `StandardScaler` | scaler fit on training pairs only, per origin | the simplest learnable model; if nothing beats persistence, Ridge shows it isn't for lack of trying simple things |
| Gradient boosting | `HistGradientBoostingRegressor(max_iter=300, random_state=0)` | otherwise defaults | *many small decision trees built in sequence, each correcting the last* — the standard workhorse for tabular data |
| MLP (exhibit) | `MLPRegressor(hidden_layer_sizes=(32,16), max_iter=2000, early_stopping=True, random_state=0)` | — | the original idea, done right: pooled data, honest evaluation. Note in the report: its internal early-stopping split is random within the training window (acceptable: it only affects stopping, never touches test data) |

All predictions are made in growth space and converted back: `X̂ = X_c(t) · exp(ĝ)`.

### 4.5 Rolling-origin evaluation

*Rolling origin = pretend, repeatedly, that "today" is some past year `T`: train only on what was observable by `T`, forecast forward, then roll `T` onward. This is the standard honest backtest for time series.*

- **Origins:** the last `K = 5` years `T` for which `T + h` is inside the snapshot (computed per horizon at runtime and printed in the report). If fewer than 3 origins are possible, raise `DegenerateEvaluationError`.
- **For each origin `T`, horizon `h`, feature set, model:** training pairs = all valid `(c, t, h)` with `t + h ≤ T`; test pairs = all valid `(c, T, h)`. Retrain from scratch per origin (seconds at this scale). By construction no training target lies after the origin — and a tripwire test enforces it.

### 4.6 Metrics

- **Per-country relative MAE vs persistence** (the headline; a MASE-style ratio computed on the test window so model and baseline are judged on identical points):
  `RelMAE_c = Σ|X̂_model − X| / Σ|X̂_persistence − X|`, sums over country `c`'s test pairs across all origins, in level space (dollars). **< 1.0 means the model beat "copy the old value" for that country.** If the denominator is 0 (constant series), the country is excluded from ratios and counted.
- **Aggregates per model × horizon:** median RelMAE across countries; **win rate** = share of countries with RelMAE < 1; number of countries.
- **Breakdown by target year** (so 2020–21 COVID-era targets are visible separately).
- **Reporting rule:** the headline README claim is h = 3, FULL features, gradient boosting vs persistence — whatever it shows.

---

## 5. Tech stack (each choice with its interview defence)

| Choice | Why | Honest alternative |
|---|---|---|
| Python ≥ 3.11 | modern typing features; matches CI | 3.10 works; no reason to support it |
| `pandas` + `numpy` | panel manipulation is exactly pandas' job; already on the CV | polars is faster but adds novelty risk for zero benefit at 5k rows |
| `scikit-learn` | all three models + pipelines + metrics in one battle-tested dependency | statsmodels ETS is the classical rep — stretch, not core |
| `requests` | a handful of cached HTTPS GETs; simplest correct tool | httpx only earns its place if async is needed — it isn't |
| `pydantic` v2 | typed, validated config and record schemas at every boundary; invalid data fails loud at the edge | dataclasses + manual checks — more code, weaker guarantees |
| `matplotlib` | two static charts for the report; zero-drama | plotly is interactive but heavier and pointless in a markdown report |
| `argparse` (stdlib) | three subcommands don't justify a dependency | click/typer are nicer at larger CLI surface |
| `pytest` + `pytest-cov` | standard; coverage gate ≥ 85% on `src/` | — |
| `ruff` (lint **and** format) + `mypy` | one fast linter/formatter + real type-checking | black+flake8 is the older two-tool version of the same thing |
| `pre-commit` | runs the gate before every commit locally | — |
| `uv` + `pyproject.toml` in CI; plain `pip install -e ".[dev]"` locally | industry-standard resolver in CI, zero new local tooling for Hira | — |
| GitHub Actions + Makefile | `make check` is the single gate, identical locally and in CI | — |
| **No TensorFlow** | 4–5k rows; heavy install and CI cost; the postmortem's own argument | keeping it would contradict the repo's thesis |

---

## 6. Architecture and modules

```
cropcast/
├── pyproject.toml            # metadata, deps, ruff/mypy/pytest config
├── Makefile                  # setup / check / test / smoke / report
├── LICENSE  NOTICE  README.md
├── .pre-commit-config.yaml
├── .github/workflows/ci.yml  # uv, python 3.12, make check — no network
├── docs/
│   ├── BUILD_PLAN.md         # this file
│   ├── DATA_SOURCES.md       # per-domain: page URL, bulk URL, licence note, access date, sha256
│   ├── DECISIONS.md          # autonomous judgement calls, appended during build
│   ├── POSTMORTEM.md         # the 2024 findings, each mapped to its fix here
│   ├── WALKTHROUGH.md        # produced at the end of the build
│   └── BUILD_REPORT.md       # produced at the end: real numbers + 60-second pitch
├── src/cropcast/
│   ├── config.py             # pydantic Settings: domains, cache dir, window, horizons, gates
│   ├── exceptions.py         # DataFetchError, SchemaValidationError, CompletenessError,
│   │                         # DegenerateEvaluationError, ReconciliationError, ...
│   ├── fetch.py              # download bulk ZIPs → cache; record url/size/sha256/date
│   ├── load.py               # read normalized CSVs from ZIPs; pydantic row validation
│   ├── panel.py              # country-year panel; validity + completeness gate; exclusion counts
│   ├── features.py           # pair construction: targets, AR / FULL features, validity reasons
│   ├── models.py             # Forecaster protocol; persistence, drift, ridge, hgb, mlp
│   ├── evaluate.py           # rolling-origin engine; RelMAE, win rate, breakdowns, reconciliation
│   ├── report.py             # reports/results.md + per-country CSV + 2 PNG charts
│   └── cli.py                # cropcast fetch | run | report
└── tests/
    ├── fixtures/             # tiny synthetic ZIPs/CSVs in FAOSTAT schema (see §8)
    └── test_*.py             # one file per module + tripwire + golden tests
```

Key interface (models are interchangeable behind one protocol):

```python
class Forecaster(Protocol):
    name: str
    def fit(self, X: np.ndarray, y: np.ndarray) -> None: ...
    def predict_growth(self, X: np.ndarray) -> np.ndarray: ...
```

---

## 7. Ordered build sequence (each step ends with its acceptance check and one conventional commit; gate green every time)

0. **Scaffold.** pyproject (pip-installable editable, `[dev]` extra), Makefile, ruff/mypy/pytest config, pre-commit, CI skeleton, MIT LICENSE, NOTICE stub, README stub. ✅ `make check` green on the empty package, locally and in CI.
1. **Source verification.** Visit each domain page; confirm the bulk URL, licence/metadata note (third-party clause check), and record everything with access date in `docs/DATA_SOURCES.md`; write the three FAO attribution lines into NOTICE in the mandated format. ✅ File complete for all three domains; **halt and report if any domain lacks a keyless bulk URL or carries a third-party restriction.**
2. **`exceptions.py` + `config.py`.** ✅ mypy clean; settings round-trip from env/defaults; invalid config raises.
3. **`fetch.py`.** ✅ unit tests download a local fixture ZIP via a monkeypatched URL; checksum recorded; corrupted download raises `DataFetchError`; **no real network in tests.**
4. **`load.py`.** ✅ fixture ZIPs parse into validated frames; a malformed fixture raises `SchemaValidationError` naming the row.
5. **`panel.py`.** ✅ golden fixture: completeness gate and exclusion counts match hand-computed values exactly.
6. **`features.py`.** ✅ hand-computed log-growths on the fixture match to 1e-12; every invalid pair carries a reason.
7. **`models.py`.** ✅ persistence and drift reproduce hand-computed forecasts on the fixture; all Forecasters satisfy the protocol.
8. **`evaluate.py`.** ✅ on a fixture where the "model" *is* persistence, RelMAE = 1.0 exactly; the leakage tripwire test fails if any training pair's target year exceeds its origin; `ReconciliationError` fires when counts don't add up.
9. **`report.py`.** ✅ golden-file test: fixture run renders byte-stable markdown (timestamps normalised).
10. **`cli.py` + `make smoke`.** ✅ `cropcast fetch|run|report` run end-to-end **offline on fixtures** in tests; `make smoke` wired for the real run (dev machine only).
11. **Real run.** Execute `make smoke`: real fetch (cached), full evaluation, real `reports/results.md`. ✅ reconciliation line balances; report contains every table in §4.6; numbers copied into `docs/BUILD_REPORT.md`.
12. **Docs.** README (results table + horizon chart first, then postmortem summary linking `docs/POSTMORTEM.md`, method, reproduce-me, attribution block), WALKTHROUGH, BUILD_REPORT with the 60-second pitch, DECISIONS tidied. ✅ docs complete; `make check` green; **stop — do not publish.** Reviews and publication happen with Hira.

---

## 8. Testing strategy (offline is non-negotiable)

- **Fixtures:** tiny **synthetic** CSVs zipped in exact FAOSTAT normalized schema (Area/Item/Element/Year/Unit/Value columns), ~4 invented countries × ~20 years, values chosen so growths, gates, and metrics are hand-computable. No real FAOSTAT rows are committed — fixtures are ours, so no licence surface at all.
- **Golden tests:** panel counts, feature values, baseline forecasts, RelMAE, and the rendered report are asserted against hand-derived expectations.
- **Tripwires:** (a) leakage — constructed case where a training pair's target postdates the origin must raise; (b) fabrication — any code path that would write into a target column raises by design (targets are read-only views); (c) reconciliation — totals must balance or the run dies.
- **CI:** `make check` = ruff + format check + mypy + pytest (coverage ≥ 85% on `src/`), on ubuntu with uv, **network disabled by construction** (no test touches a URL that isn't monkeypatched to a local file).
- **Local Windows parity:** everything must also pass in a plain pip venv (`pip install -e ".[dev]"`, `make check` — with Make targets kept shell-portable; if Make is awkward on Hira's machine, the same commands are documented verbatim in README).
- `make smoke` is the only thing that touches the network, and only on a dev machine.

## 9. Honest limitations (README section, written before results exist so it can't be tuned to them)

- Annual macro data: ~30 usable years per country; even pooled, effective information is modest, and long-horizon macro forecasting from four variables is intrinsically hard. A likely finding is that **nothing beats persistence by much** — that finding is the point, not a failure.
- Export values are current US$: exchange-rate and inflation effects are baked in and not deflated.
- FAOSTAT revises history: results are tied to the recorded access date.
- The 2020–21 targets sit in the COVID trade shock; the per-year breakdown exposes this rather than averaging it away.
- A pooled model assumes partially shared growth dynamics; genuinely different mechanisms (oil re-exporters vs subsistence economies) are only captured through the input features. No country-identity features in core.
- No uncertainty intervals (stretch: quantile gradient boosting). No causal claims anywhere.

## 10. README and CV framing (truthful; numbers filled from the real report)

**README opening (suggested):**
> My MSc coursework forecast countries' agricultural export values with a neural network and scored **R² = −0.30** — worse than guessing the mean — because the pipeline quietly rewrote its own test labels, imputed its target, and never checked a baseline. CropCast is the rebuild: FAOSTAT data fetched under CC BY 4.0, leakage-free rolling-origin backtesting, per-country evaluation against naïve baselines. Headline: [e.g. "gradient boosting beats persistence in N% of countries at 3 years (median RelMAE = X); at 1 year, persistence is nearly unbeatable — and here's why that's the honest result"].

**CV bullet (Selected Projects, once live):**
> **CropCast — honest ML forecasting on FAOSTAT trade data** *(github.com/alam-hira/cropcast)* — Postmortem + rebuild of my MSc forecasting project: pooled gradient-boosting/Ridge/MLP models in log-growth space over ~190 countries, rolling-origin backtests, per-country MASE-style scoring vs naïve baselines, zero imputation, fully offline test suite, CI-green. [Headline number.]

## 11. Postmortem content spec (`docs/POSTMORTEM.md`)

One section per finding, each with: what the 2024 code did (plain description, no code copied in), why it invalidates results, and the CropCast mechanism that makes it impossible. Findings: (1) outlier-mean overwrite fabricating ~8% of test labels; (2) zero→NaN→kNN imputation including the target; (3) whole-dataset feature selection; (4) no baseline; (5) ~12-row deep networks per country, batch size larger than the training set; (6) pooled raw-dollar metrics and the meaningless 101% MAPE; (7) minor: summing per-crop yields across incompatible units; report/code mismatches. Tone: forensic, not self-flagellating — every finding ends in its fix.

## 12. Stretch (only if core ships clean)

ETS via statsmodels as a classical per-country competitor · quantile HGB intervals · country-dummy ablation · deflated-USD sensitivity check.

---

## 13. Claude Code kick-off prompt (paste verbatim as the first message of the build session)

```text
You are building CropCast autonomously. This prompt is self-contained and must survive total
context loss: whenever you are unsure of state, re-run the ORIENTATION block instead of asking.

ORIENTATION (run at the start of EVERY session, including this one):
1. git status && git log --oneline -15   (if not a git repo yet: git init, first commit will be step 0)
2. git pull --ff-only   (only if a remote exists — Hira may have edited on github.com)
3. Read docs/BUILD_PLAN.md in full. It is the source of truth. Identify the highest completed
   step from the commit history (commits are conventional and map to steps), and resume at the
   next step. Read docs/DECISIONS.md if present.

ENVIRONMENT: Windows 11, VS Code, plain pip virtualenv (python -m venv .venv; pip install -e ".[dev]").
uv is used in CI only. Everything must pass in BOTH. Keep shell commands Windows-compatible or
provide documented equivalents in README.

RULES (non-negotiable):
- AUTONOMOUS MODE: never pause to ask. Judgement calls get a sensible default + a dated entry in
  docs/DECISIONS.md + a code comment at the site. Exceptions where you MUST stop and report to
  Hira instead of improvising: (a) a FAOSTAT domain fails licence/bulk-URL verification in step 1;
  (b) no total-agriculture aggregate item exists in TCL (do NOT sum item rows); (c) fewer than 3
  rolling origins are possible.
- Work strictly in the ordered build sequence (§7). One conventional commit per step minimum
  (feat:/fix:/docs:/test:/polish:), and `make check` must be green at every commit. Fix forward;
  never rewrite history.
- Fail loud, never fabricate: no imputation anywhere, targets are never modified, every exclusion
  is counted, reconciliation must balance (§2, §4).
- Tests are fully offline: no network, no downloads in pytest or CI. Only `make smoke` (step 11,
  dev machine) touches the real FAOSTAT bulk URLs recorded in docs/DATA_SOURCES.md.
- No coursework artifacts: the 2024 notebook/report/CSVs are never added to this repo.
- Explanations: code comments and docs must explain non-obvious choices in plain English —
  Hira will study this repo to learn the methods.

SESSION HYGIENE: start a fresh session per major phase (steps 0–2, 3–6, 7–10, 11–12) and
re-run ORIENTATION each time. If a session hangs or degrades: stop it, open a fresh session,
re-orient from the repo. Never wait on a hung session.

DELIVERABLES AT THE END (step 12): docs/WALKTHROUGH.md (how the system works, module by module,
plain English); docs/BUILD_REPORT.md (what was built, every real headline number from
reports/results.md, deviations from spec with reasons, and a 60-second interview pitch);
README per §10. Then STOP. Do not create a GitHub repo, do not publish, do not run reviews —
those happen with Hira in the planning thread.

Begin with ORIENTATION, then step 0.
```
