# Code-quality review

Adversarial engineering-quality review of CropCast, conducted against `docs/BUILD_PLAN.md`
(§2 principles, §5 stack, §6 architecture, §8 testing) at commit `ecdbb60` (tree clean).
Scope is **engineering quality only** — statistical/behavioural correctness is a separate
review. Every item on the attack list below is either a finding or is cleared with concrete
evidence ("looks fine" was not accepted as evidence).

The full gate (`python tasks.py check` = ruff + ruff-format + mypy-strict + pytest with
coverage) was **green before and after** every change in this review.

## Findings

| ID | Sev | File | Description | Status |
|---|---|---|---|---|
| Q1 | P1 | `src/cropcast/config.py` → `panel.py` | `Settings.year_min`/`year_max` documented, validated and env-parsed as a window clip but never applied by `build_panel` — a silent no-op on a reachable, documented path | **fixed** |
| Q2 | P2 | `src/cropcast/load.py` | `FaostatRow` pydantic model is defined and referenced only in docstrings — never instantiated or validated against | logged |
| Q3 | P3 | `src/cropcast/cli.py` | `_build_context` formats the access date with `strftime("%d %B %Y")`; `%B` is locale-dependent, so the real-run citation month name could localise on a non-English machine | logged |
| Q4 | P3 | `src/cropcast/cli.py` | `_SOURCE_UPDATE_YEARS.get(d.code, "")` yields an empty citation year if a domain is reconfigured without updating the map (fine for the three default domains) | logged |
| Q5 | P3 | `.gitignore`, `.gitattributes` | Comments reference `tests/fixtures/` and committed `*.zip` fixtures; fixtures are actually generated in code (`tests/synthetic.py`), so those paths do not exist | logged |

**Count: 5 found — 1 fixed (the sole P0/P1), 4 logged (P2/P3, not fixed per protocol).**

### Q1 (P1, fixed) — the year-window clip was a silent no-op

`Settings.year_min` / `year_max` ([config.py:106-107](../src/cropcast/config.py#L106-L107)) are
documented ("Optional clip of the panel window (inclusive). None means 'use the whole
snapshot'"), guarded by a cross-field validator (`year_min <= year_max`), and parsed from
`CROPCAST_YEAR_MIN` / `CROPCAST_YEAR_MAX` in `from_env`. But no code ever read them:
`build_panel` ignored them entirely, and `evaluate.rolling_origins` derives the window from
`panel.report.year_min/max`, which are the *actual data* extents. `§6` of the build plan lists
config as owning "window", and the field's own docstring promises a clip — so setting it and
seeing nothing happen is a real defect (misleading claim on a reachable path), not merely dead
code.

Demonstrated before the fix (`year_min=2004, year_max=2011` on a 2000–2015 series):

```
panel window       : 2000 2015   (expected 2004 2011)
total_observations : 16          (expected 8; 16 = clip ignored)
```

**Fix:** apply the clip in `build_panel` immediately after item selection, so totals, the
aggregate split, validity, the completeness gate, and the reconciliation are all computed on the
clipped window. An empty window still fails loud via the pre-existing `CompletenessError`.
Regression tests (`test_year_window_clip_restricts_the_panel`,
`test_year_window_open_ended_clip`) were **added first and observed to fail**, then pass after
the fix. Commit `fix: apply settings year-window clip in build_panel`.
Recorded in `docs/DECISIONS.md` (2026-07-16).

### Q2 (P2, logged) — `FaostatRow` is decorative

The pydantic `FaostatRow` model is never instantiated; validation on the loaded frames is
vectorized (a deliberate, documented choice — 17M rows, see `DECISIONS.md` 2026-07-15). The
model is retained as a "contract"/documentation and does contribute to import-time coverage, but
no data flows through it. This is intentional per that decision, so it is logged, not removed.

### Q3–Q5 (P3, logged)

Q3: locale-dependent month formatting affects only the real-run citation string (baked once into
run state); the golden test injects a fixed date, so determinism of `render_markdown` is
unaffected. Q4: robustness edge for a hypothetical fourth domain. Q5: stale comments; harmless.

---

## Attack-list evidence (items cleared)

**1. Test honesty.** *Cleared, with one fix upstream unrelated to honesty.*
- Golden values are hand-derivable and carry their derivation in comments. `test_panel.py`
  documents the 16/13/11/16-observation fixture and its 29-in-panel / 11-excluded arithmetic;
  I re-derived the reconciliation (agg 16 + missing 1 + nonpositive 1 + in-panel 29 + gate 11 =
  58 = total) by hand and it matches. `test_features.py` re-derives every exclusion count
  (`missing_target=1, missing_base=1, missing_ar_lag=3, valid=1` for the 2004-gap fixture —
  verified by hand) and asserts log-growths to 1e-12. `test_evaluate.py` pins the two values that
  are provably exact by construction: persistence-as-model ⇒ RelMAE = 1.0 (numerator ≡
  denominator), and drift on a pure geometric series ⇒ error 0 ⇒ RelMAE ≈ 0.
- The report goldens (`tests/golden/results.md`, `results_by_country.csv`) are a **formatting**
  snapshot; the numbers inside (1.000, 0.000, 10 pairs, 5 pairs/country) are the same
  hand-derivable persistence/drift values and are independently asserted in
  `test_evaluate.py`/`test_cli.py`. This is not a circular test — no expected number originates
  from running the module under test as its own oracle.
- No tautological/over-mocked tests found: assertions are on real computed outputs (shapes,
  finiteness, corrcoef>0.95 for the Ridge signal test, exact counts).
- **Coverage is not theatre.** Reported 100% line+branch on `src/`. `pragma: no cover` appears
  4× only, all justified: two `if __name__ == "__main__"` entry points, and two genuinely
  unreachable defensive branches in `load.py` (pandas always yields ≥1 chunk; latin-1 decodes any
  byte string). `[tool.coverage.report].exclude_lines` are the standard set (pragma,
  `TYPE_CHECKING`, `raise NotImplementedError`, `...` Protocol stubs) and hide no real logic.
  `[tool.coverage.run].source = ["cropcast"]` measures the installed package, excludes nothing
  from `src/`.

**2. Offline guarantee.** *Cleared (P0 clean).* The only network module is `fetch.py`, whose
sole call site is `_stream_to_file` (`requests.get`). Every test that touches fetch monkeypatches
that seam: `test_fetch.py` and `test_cli.py` replace `fetch._stream_to_file`, and the two
seam-level tests replace `requests.get` with `_FakeResponse`. A grep for
`requests|urllib|socket|http|urlopen` across `tests/` shows only monkeypatched usages and
`https://example…` string literals — no real host. CI (`.github/workflows/ci.yml`) runs
`make check` → `tasks.py check`, which never invokes `smoke`; the only networked task (`smoke`)
is dev-machine-only. Dependency installation in CI is network, but that is the toolchain, not the
test suite.

**3. Typing and validation.** *Cleared.* `[tool.mypy] strict = true`, `files = ["src",
"tasks.py"]`; `mypy` reports "no issues found in 13 source files". The only override
(`sklearn.*`, `matplotlib.*` → `ignore_missing_imports`) is legitimate (those ship no stubs) and
is not a blanket ignore of first-party code; the two `# type: ignore[attr-defined]` in
`models.py` are narrow, on the `object`-typed sklearn estimator. Pydantic sits at the real
boundaries: `Settings`/`DomainSpec` (config), `DomainArtifact` (fetch, round-tripped via
`model_validate_json`), `PanelReport`/`PairReport`/`EvalReport` (reconciliation), and the CLI
run-state rehydrates `PanelReport(**…)`/`EvalReport(**…)` through pydantic. Loaded rows are
validated by vectorized pandas checks instead of per-row pydantic — a documented deviation
(`DECISIONS.md` 2026-07-15) driven by the 17M-row file; the checks are strict and fail loud
(`SchemaValidationError` names the offending file row). See Q2 for the unused `FaostatRow`.

**4. Exceptions.** *Cleared (no P0 fabrication path).* Named exceptions fire where the spec
demands: `DataFetchError` (HTTP failure, empty/ non-ZIP download, checksum mismatch),
`SchemaValidationError` (missing column, blank Area/Item/Element, non-integer Year, non-numeric
Value, duplicate area-year, missing covariate selection), `AggregateItemNotFoundError` (no total
aggregate — the mandated halt, never sum item rows), `CompletenessError` (no country passes the
gate), `DegenerateEvaluationError` (< min_origins), `ReconciliationError` (three layers: panel,
pairs, evaluation). No bare `except`. The two caught-exception sites are narrow and defensible:
`_is_aggregate_area_code` catches `(TypeError, ValueError)` to classify a non-numeric area code
as "not an aggregate" (documented, tested), and `fetch._detect_encoding` catches
`UnicodeDecodeError` to try the next encoding. No imputation exists anywhere; invalid data is
excluded and counted, never defaulted — targets are recomputed fresh and never written.

**5. Reproducibility hygiene.** *Cleared.* Every stochastic estimator is seeded:
`HistGradientBoostingRegressor(random_state=…)` and `MLPRegressor(random_state=…)`; Ridge is
deterministic; `_model_specs` threads `settings.random_state` (default 0) into both. Baselines
are deterministic. `render_markdown` takes an injected `generated_at` (not the clock), so the
report is byte-stable given a snapshot — the golden test asserts exactly that. The fetch cache
defaults to `~/.cache/cropcast` (`_default_cache_dir`) and `fetch.py` never writes inside the
repo; `.gitignore` additionally guards `/cache/`, `/data/`, `*.faostat.zip`. (Minor: Q3 locale
formatting.)

**6. Structure and duplication.** *Cleared apart from Q2.* Module boundaries match §6
(fetch → load → panel → features → models → evaluate → report → cli); each module has one job.
Reconciliation is a repeated *pattern* (`PanelReport.check`, `PairReport.check`,
`EvalReport.check`) but each guards a genuinely different accounting identity — not copy-paste.
Test helpers named `make_panel`/`_make_panel` recur across three test files with per-file
shapes; acceptable test-local duplication. No functions doing three jobs; no dead code beyond the
decorative `FaostatRow` (Q2).

**7. Packaging and DX.** *Cleared.* `pip install -e ".[dev]"` succeeds in a clean venv (the
project imports and the whole gate runs). `pyproject` metadata is coherent: `name=cropcast`,
`version=0.1.0` (matches `__version__`), `license=MIT` (matches `LICENSE`/`NOTICE`),
`requires-python=">=3.11"`, `py.typed` shipped. The gate is a single source of truth: `Makefile`
targets delegate to `tasks.py`, CI runs `make check`, and the README documents
`python tasks.py check` as identical — no drift. Windows parity holds: no hardcoded `/` in
`src/` (all paths via `pathlib`), no shell-isms in source; `tasks.py` invokes tools as
`python -m <tool>`; `.gitattributes` pins `eol=lf` so recipes work on Linux CI from the Windows
machine. The full gate was exercised on Windows 11 / Python 3.14 during this review. (Minor: Q5
stale ignore comments.)

**8. Comments and docs.** *Cleared.* Non-obvious choices are explained at the site in plain
English (leakage-free split, growth space, the aggregate-discovery halt, the cache fast-path,
`na_filter=False` to distinguish blank from non-numeric). README/BUILD_REPORT/DATA_SOURCES/NOTICE
are internally consistent (attribution years `TCL 2025 / QI 2026 / RP 2025` match
`cli._SOURCE_UPDATE_YEARS` and the manifest update dates). The fix in Q1 added a matching
docstring bullet and a site comment.

---

## Verification

- Before: `python tasks.py check` green — 120 passed, 100% coverage.
- Regression tests added, observed failing (`assert (2000, 2015) == (2004, 2011)`), then passing.
- After: `python tasks.py check` green — **122 passed, 100% line+branch coverage on `src/`**,
  ruff + ruff-format clean, mypy-strict clean. Gate green at the fix commit.

No logic-review work was performed and nothing was published, per the review's stop condition.
