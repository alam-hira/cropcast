# Decisions log

Autonomous judgement calls made during the build, newest first. Each entry records
the decision, its rationale, and where it lives in the code so it can be defended or
revisited. The build plan (`docs/BUILD_PLAN.md`) remains the source of truth; this log
only covers choices the plan left open.

---

## 2026-12-24 — Archive the 2024 coursework code and results in `legacy/2024-coursework/`

**Context.** The build plan kept every coursework artifact out of the repo, so the postmortem
could only describe the 2024 code. That left its findings uncheckable by a reader.

**Decision.** Commit the notebook's code cells (`notebook_code.py`, outputs removed) and its
results file (`results.csv`), with a README that maps each postmortem finding to its lines.
This reverses the plan's "never committed" rule for these two files only. The submitted
report, the nine FAOSTAT input downloads, and the HTML export with outputs stay out.

**Details.** `results.csv` carries FAOSTAT TCL-derived values, so the folder README gives FAO's
attribution. The folder is outside `_SOURCES` in `tasks.py`, `testpaths`, and the coverage
source, so CI never lints, tests, or runs it.

---

## 2026-07-17 — Disclose the 2024 partial-estimate share as ~40% "non-official", not ~38% "estimated"

**Context.** The h=3 headline forecasts to 2024, and 2024 is materially less official than the
years before it. Both reviews already knew this: `docs/REVIEW_LOGIC.md` (L5) logged the flag
counts, and `docs/AUDIT_FIXES.md` (A4) reproduced them independently. Neither number reached
the README, so a reader had no way to know that part of what the model is scored against at
the far horizon is itself an estimate. Added as a README limitation.

**Judgement call — the share is ~40%, not the ~38% in REVIEW_LOGIC.** Re-counted from the
cached snapshot (SHA `0598c7ac…`), on the actual target series (item 1882, `Export value`):

| year | A (official) | E (estimated) | X (int'l org) | total | non-official |
|---|---|---|---|---|---|
| 2022 | 155 | 20 | 25 | 200 | 22.5% |
| 2023 | 153 | 18 | 29 | 200 | 23.5% |
| **2024** | **119** | **34** | **46** | **199** | **40.2%** |

This reproduces AUDIT_FIXES A4 exactly and confirms its 40.2%. REVIEW_LOGIC's "~38%" does not
follow from its own counts — 80/199 is 40.2% — so the README uses ~40%. The review docs are
dated records of what each review found and are **left unamended**; correcting them in place
would rewrite history rather than record it, which is what this log exists to avoid. Restricted
to the 198 panel countries the figure is 40.1%, so the choice of denominator does not matter.

**Judgement call — "estimates *or international-organisation figures*", not "FAO estimates".**
The 40.2% is `E` + `X`. Only `E` (17.1%) is strictly an FAO estimate; `X` is a figure from an
international organisation, which is not "reported by the country" but is also not FAO
guessing. Describing the whole 40% as "FAO estimates" would overstate the case by more than
a factor of two, so the README names both components and gives the raw counts. The honest
claim is "not confirmed official truth", and that is what is written.

**Where.** `README.md` (Honest limitations). No code change; the loader already parses the
`Flag` column and deliberately does not gate on it (REVIEW_LOGIC L5).

---

## 2026-07-17 — A *targeted* deny-list invariant, not a general nested-aggregate search (audit AF4)

**Context.** The deny-list below is proven complete — but only for the 2026-07-15 snapshot
(SHA `0598c7ac…`). The audit (`docs/AUDIT_FIXES.md`, A1) established that by an exact MILP
search over all 215 sub-5000 areas, and its own conclusion is that the proof is
*snapshot-specific*. FAOSTAT revises its area list, so a future `cropcast fetch` could add a
14th nested aggregate that would silently score as a country — the recurring maintenance risk
both reviews flag and the README already discloses. AF4 left the guard as an open decision.

**Decision.** Implement the **targeted** invariant the audit recommended, and explicitly not
the general one. On every real build, assert (a) every denied Area Code is still present in
the snapshot, and (b) the one known roll-up identity, `351 == 41 + 96 + 128 + 214`, still
holds within a relative tolerance of 1e-6, across every year 351 reports. Either failure
raises the new `DenyListInvariantError`, naming the check and the codes involved.

**Why not the general "does any area equal the sum of the others" guard.** That question is
subset-sum. The exact form is the audit's MILP over 215 areas — minutes per run, far too slow
for every build — and the affordable alternative is an approximation that would *look* like a
completeness guarantee without being one. This project's whole thesis is that a check must
mean what it appears to mean, so a guard that quietly downgrades "no nested aggregate exists"
to "none was noticed" is worse than no guard at all. The targeted pair costs nothing
measurable, guards the **actual trigger** for a new nested aggregate (FAOSTAT restructuring
its areas), and promises exactly what it checks and no more. The README's disclosure of the
residual risk therefore stands unchanged — this narrows the risk, it does not retire it.

**Judgement call — the invariant is opt-in, and the real path opts in.** `build_panel` takes
`verify_deny_list` (default off); `cli.cmd_run` passes `True`. The synthetic fixtures are a
handful of invented areas, not FAOSTAT's real list, so holding them to the real snapshot's
structure would assert nothing about FAOSTAT and would only couple the unit tests to it. The
alternative — auto-detecting "this is the real snapshot" by, say, an area count threshold —
is precisely the kind of approximate guess this entry rejects everywhere else.

**Judgement call — two skip guards, and the residual they leave.** The check skips when there
is no `area_code` column, and when the data carries *none* of the denied codes (the CLI's
synthetic fixtures have that shape). Both mean the deny-list never applied, so it cannot have
been violated; firing there would report a FAOSTAT "restructure" for data that never had
FAOSTAT's structure. The honest residual: a snapshot in which *every* denied code vanished at
once also skips. That is a wholesale replacement of FAO's area coding rather than the
incremental drift this guards, and claiming to catch it would be the same false promise.

**Judgement call — the invariant runs before the year clip.** It asks what the *snapshot*
contains, and the dissolved states legitimately stop reporting decades before the snapshot
ends (USSR: 1991). Run after the clip, a perfectly sound `CROPCAST_YEAR_MIN=2010` build would
report a restructure. Pinned by `test_deny_list_invariant_checks_the_unclipped_snapshot`.

**Verified.** The invariant passes on the real cached snapshot, and the panel is byte-for-byte
the same as the committed report: 198 included / 202 considered / 4 excluded / 68 aggregates /
13 nested-dissolved / 11,427 valid / 0 missing / 123 nonpositive. No result moved, so
`reports/` was not regenerated.

**Where.** `src/cropcast/panel.py` (`_verify_deny_list_invariant`, `_verify_china_rollup`,
`_CHINA_ROLLUP_CODE`, `_CHINA_PART_CODES`, `_ROLLUP_REL_TOLERANCE`, `_as_area_code`),
`src/cropcast/exceptions.py` (`DenyListInvariantError`), `src/cropcast/cli.py` (`cmd_run`);
regression tests in `tests/test_panel.py` (`test_deny_list_invariant_*`), written and observed
failing (`DID NOT RAISE`) before the implementation.

---

## 2026-07-17 — Exclude nested roll-ups and dissolved states (logic review)

**Context.** The 2026-07-15 decision below excluded FAOSTAT areas with Area Code >= 5000
and explicitly logged the sub-5000 nesting ("China" as mainland + Taiwan + Hong Kong +
Macao) as a **known limitation, not fixed** — "untangling those is out of scope". The
logic review checked what that actually left in the panel of the real TCL snapshot, and
the answer was nine non-country areas inside the claimed "207 countries":

| Area (code) | Why it is not a country | Last valid year |
|---|---|---|
| China (351) | equals mainland + Taiwan + Hong Kong + Macao in **all 64 years** (verified); all four parts are also in the panel | 2024 |
| China, excl. intra-trade (265) | derived aggregate — a third China series | 2024 |
| Belgium-Luxembourg (15) | dissolved 1999; both successors in the panel | 1999 |
| Czechoslovakia (51) | dissolved 1992; both successors in the panel | 1992 |
| Ethiopia PDR (62) | dissolved 1993; both successors in the panel | 1992 |
| Serbia and Montenegro (186) | dissolved 2006; both successors in the panel | 2005 |
| Sudan (former) (206) | partitioned 2011; both successors in the panel | 2011 |
| USSR (228) | dissolved 1991; successors in the panel | 1991 |
| Yugoslav SFR (248) | dissolved 1992; successors in the panel | 1991 |

China (351) and China (265) run to 2024, so they were **scored as countries** — they sat
in the median RelMAE and the win-rate denominator while double-counting economies that
were also scored separately. The seven dissolved states end by 2011, so they contributed
only *training* pairs, never test pairs.

**Decision.** Exclude all thirteen known non-country areas below the 5000 cut (the nine
above plus four EU "(excluding intra-trade)" aggregates that the 12-year gate happened to
drop anyway), counting them separately from the >= 5000 aggregates so the panel
reconciliation still balances. Keep the four China reporting economies (41, 214, 96, 128):
they are genuine separate entities, and only the roll-up double-counts.

**Why this reverses the "out of scope" call.** The cost estimate was wrong: the fix is a
13-entry deny-list, not an untangling exercise. And the limitation note only ever
disclosed the China nesting — it never mentioned the dissolved states or the derived
"(excluding intra-trade)" series. With the cost near zero and the framing explicitly
per-country ("207 countries", "Vanuatu and the USA count equally"), disclosure was not an
adequate substitute for correctness.

**Why a deny-list and not a rule.** There is no code range or flag in the bulk file that
separates these from real countries — FAOSTAT's own area-group file would be another
download and another licence surface. A short, explicit, commented list keyed by stable
area code is auditable and fails visibly (a code that vanishes simply stops matching)
rather than silently reclassifying countries. Codes are parsed to `int` before matching,
so a zero-padded code cannot silently bypass the filter.

**Where.** `src/cropcast/panel.py` (`_NON_COUNTRY_AREA_CODES`, `_split_off_non_countries`,
`_is_non_country_area_code`); regression tests in `tests/test_panel.py`
(`test_nested_rollup_and_dissolved_areas_are_excluded_and_counted`,
`test_noncountry_filter_survives_zero_padded_area_codes`). Found and fixed in the logic
review (`docs/REVIEW_LOGIC.md`), which records the old→new result deltas.

---

## 2026-07-16 — Wire up the `year_min` / `year_max` panel-window clip (code-quality review)

**Context.** `Settings.year_min` / `year_max` were documented as an inclusive "clip of
the panel window", carried a cross-field validator, and were parsed from
`CROPCAST_YEAR_MIN` / `CROPCAST_YEAR_MAX` — but `build_panel` never consumed them.
`evaluate.rolling_origins` reads `panel.report.year_min/max`, which are the *actual data*
min/max, not the requested clip. Net effect: the fields were a silent no-op, so a user
clipping the window (to exclude the COVID targets, or to match the spec's expected
≈1991–2023 range) got the full snapshot with no error and no effect.

**Decision.** Apply the clip inside `build_panel`, immediately after item selection, so
every downstream count (totals, aggregate split, validity, completeness gate,
reconciliation) is computed on the clipped window. This makes behaviour match the field's
long-standing documentation rather than reversing any decision. An empty window continues
to fail loud via the existing `CompletenessError` (no country meets the gate).

**Where.** `src/cropcast/panel.py` (`build_panel`); regression tests in
`tests/test_panel.py` (`test_year_window_clip_restricts_the_panel`,
`test_year_window_open_ended_clip`). Found and fixed in the code-quality review
(`docs/REVIEW_CODE_QUALITY.md`).

---

## 2026-07-15 — Real FAOSTAT names: element "Export value", aggregate item "Crops and livestock products" (1882)

**Context.** Step 11 (first real fetch) is where the aggregate-item discovery rule runs
against live data. Inspecting the cached TCL file revealed two facts the placeholder specs
got slightly wrong:

1. The trade element is spelled **"Export value"** (lower-case v), not "Export Value".
2. There is **no** item literally named "Agricultural products, total". The FAOSTAT
   total-agriculture aggregate in TCL is **item code 1882, "Crops and livestock products"**
   — the domain's own grand total (crops + livestock). The only other total-like item is
   "Total Merchandise Trade" (code 10), which includes non-agricultural merchandise and is
   therefore too broad.

**Decision.** Set `TARGET_ELEMENT = "Export value"` and add "crops and livestock products"
to the discovery's known-aggregate names, so `discover_aggregate_item` selects item 1882
automatically. This is a genuine FAOSTAT-provided aggregate in a single consistent unit
(1000 US$) — **not** a sum of per-item rows — so the halt condition (b) is not triggered.
Recorded the chosen item name and code in `docs/DATA_SOURCES.md`.

**Covariates verified against the same real data:** QI element "Gross Production Index
Number (2014-2016 = 100)" (substring-matched; the per-capita variant is correctly excluded)
on item "Agriculture"; RP element "Agricultural Use" on item "Pesticides (total)". Both
specs matched as written — no change needed.

**Where.** `src/cropcast/panel.py` (`TARGET_ELEMENT`, `_AGGREGATE_ITEM_EXACT`),
`docs/DATA_SOURCES.md`.

---

## 2026-07-15 — Exclude FAOSTAT regional/group areas so the panel is per-country

**Context.** FAOSTAT's "Area" dimension mixes individual countries with regional and
economic-group aggregates ("World", "Africa", "European Union (27)", income groups). The
build is framed as *per-country* ("~190 countries"; "Vanuatu and the USA count equally"),
but the spec §4.1 does not spell out how to drop the aggregates.

**Decision.** Treat an area as an aggregate (and exclude it from the panel, counting how
many) when its FAOSTAT Area Code is >= 5000 — FAO's documented convention where 5000 is
"World" and 5100–5999 are regions/economic groups, while individual countries/territories
sit below 5000. If no Area Code column is present (e.g. a minimal fixture), no area filter
is applied and the excluded count is 0.

**Why.** Keeping regional aggregates would double-count members inside their region totals,
inflate the country count, and mix aggregates with members in both the pooled model and the
per-country metrics — contradicting the per-country framing. The area-code convention is
stable and documented.

**Known limitation (documented, not fixed).** FAOSTAT also has *within-region* nested
areas below code 5000 (e.g. "China" as mainland + Taiwan + Hong Kong + Macao). Untangling
those is out of scope; noted as a limitation in the README.

**Where.** `src/cropcast/panel.py` (`_is_aggregate_area_code`, exclusion counting).

---

## 2026-07-15 — Aggregate-item selection lives in panel.py with an override hook

**Context.** The spec's aggregate-item discovery rule (choose the total-agriculture
aggregate item in TCL for Export Value at first real run) needs a home. Config is meant
for "domains, cache dir, window, horizons, gates," and the exact item name is only known
after the real fetch (step 11).

**Decision.** Keep the target element name and the ordered aggregate-item name patterns as
constants in `panel.py`, with `discover_aggregate_item()` implementing the rule and
`build_panel(..., item_override=...)` allowing an explicit pin. This keeps `Settings` lean;
once step 11 identifies the real item, it is recorded in `docs/DATA_SOURCES.md` and can be
pinned via the override. If no total-agriculture aggregate exists, discovery raises
`AggregateItemNotFoundError` — the mandated halt (never sum per-item rows).

**Where.** `src/cropcast/panel.py`.

---

## 2026-07-15 — Vectorized load validation, not per-row pydantic

**Context.** The architecture note for `load.py` says "pydantic row validation," and step 4
must fail loud (SchemaValidationError naming the row) on a malformed file. But the TCL
trade file has ~17 million rows; constructing a pydantic model per row would take minutes
to hours and is not viable.

**Decision.** Validate the schema with **vectorized pandas checks** (required columns
present; Area/Item/Element non-empty; Year an integer; Value either blank=missing or a
real number) applied per chunk, raising `SchemaValidationError` that names the offending
file row and its contents. A pydantic `FaostatRow` model still pins the canonical schema
as a documented contract and is available for typed single-record access. This keeps
fail-loud validation at the data edge without an intractable per-row loop.

**Also decided here:**

- **Chunked reading with an optional `elements` filter.** The loader reads the CSV in
  500k-row chunks and can keep only requested elements (e.g. "Export Value"), so the big
  file never has to sit fully in memory. All rows are still schema-validated before any
  filtering — a malformed row anywhere fails the run.
- **Tolerant encoding.** FAOSTAT CSVs are not always UTF-8 (their metadata shows cp1252
  artefacts), so the reader sniffs UTF-8 and falls back to latin-1.
- **Test fixtures are generated in code** (`tests/synthetic.py`), not committed binary
  ZIPs: deterministic, human-readable, values chosen for hand-computation, and trivially
  "ours" (no real FAOSTAT rows). This satisfies the plan's synthetic-fixture requirement
  while keeping the repo free of opaque blobs.

**Where.** `src/cropcast/load.py`, `tests/synthetic.py`.

---

## 2026-07-15 — TCL trade data (UNSD/Eurostat provenance) does not trigger a halt

**Context.** Build step 1 must halt and report if any chosen FAOSTAT domain "carries a
third-party restriction." The FAO terms page carries a general clause: databases "may
include data provided by third parties which may not be redistributed … without the
consent of the original data provider," and it is the user's responsibility to check per
dataset. The TCL (trade) dataset's own metadata states its data "is mainly provided by
UNSD, Eurostat, and other national authorities."

**Decision.** Proceed with TCL; this is provenance, not a redistribution restriction.
FAO collects, processes (IMTS methodology: outlier checks, mirror data, food-aid
additions) and disseminates TCL as its own value-added corporate statistical product
under CC BY 4.0. FAOSTAT's dataset metadata flags **no** dataset-specific restriction,
and TCL's CC BY 4.0 status was independently confirmed on 2026-07-15. The general
"responsibility to check" clause was discharged by this check; QI and RP are entirely
FAO-produced with no third-party provenance at all.

**Why this is the right call.** A halt is reserved for a *specific* dataset restriction
(e.g., a domain FAO flags as embedding non-redistributable third-party data). None of the
three domains carries one. Treating ordinary upstream sourcing as a restriction would
make virtually every FAOSTAT domain un-usable, which is not what the clause means.

**Where.** `docs/DATA_SOURCES.md` (per-domain third-party check), `NOTICE` (attribution).

---

## 2026-07-15 — Cross-platform task runner instead of a Makefile-only gate

**Context.** The plan names `make check` as the single quality gate and uses `uv` in
CI. On the Windows development machine neither `make` nor `uv` is installed, and the
plan explicitly anticipates this ("if Make is awkward on Hira's machine, the same
commands are documented verbatim in README").

**Decision.** Put the gate's command sequences in a dependency-free stdlib script,
`tasks.py`, invoked as `python tasks.py check`. The `Makefile` targets delegate to it
one-for-one, so `make check` (CI/Linux) and `python tasks.py check` (Windows) run the
identical commands. This keeps a single source of truth and avoids drift between a
Makefile and separately-documented Windows commands.

**Why not alternatives.** Duplicating commands in a Makefile *and* in README risks the
two drifting as the gate evolves over 12 build steps. Requiring Hira to install make on
Windows adds tooling for no benefit. A PowerShell-only script would not run in Linux CI.

**Where.** `tasks.py`, `Makefile`, README "Setup and the quality gate" section.

---

## 2026-07-15 — Target Python 3.11 though the dev machine runs 3.14

**Context.** The plan requires Python ≥ 3.11 and pins CI to 3.12. The local interpreter
is 3.14.

**Decision.** Set `requires-python = ">=3.11"` and ruff `target-version = "py311"`, so lint
rules assume the lowest supported version (the safe, conservative choice) while the code
runs on 3.12 (CI) and 3.14 (local). No 3.11-incompatible syntax is used.

**Amendment (step 4).** mypy's `python_version` is pinned to **3.12**, not 3.11: numpy's
bundled stubs use PEP 695 `type` statement syntax that mypy only parses under
`--python-version >= 3.12`, so a 3.11 target made mypy fail while merely *parsing* numpy.
3.12 is the CI runtime, so this matches where the gate actually runs; ruff stays at py311
to keep the code installable and runnable on the 3.11 floor. (No environment here actually
runs 3.11 — it is only the declared minimum.)

**Where.** `pyproject.toml` (`[project]`, `[tool.ruff]`, `[tool.mypy]`).
