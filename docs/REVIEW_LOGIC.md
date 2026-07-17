# Logic and behaviour review

Adversarial statistical/behavioural review of CropCast, conducted against `docs/BUILD_PLAN.md`
(§4 exact definitions is the contract) at commit `b3202b8`, with the real 2026-07-15 FAOSTAT
snapshot from the local cache. Scope is **logic and behaviour** — engineering quality was a
separate review (`docs/REVIEW_CODE_QUALITY.md`).

Ground rule for this review: every claimed result was assumed wrong until re-derived from the
raw data by an independent implementation. Each attack-list item below is either a finding or
is cleared with the evidence that cleared it.

The full gate (`python tasks.py check`) was green before and after every change.

**Starting state.** The working tree was not clean: it carried an uncommitted, incomplete
attempt at the area filter (24 tests failing, `PanelReport` schema changed, goldens stale).
Its substance was verified independently against the snapshot before being adopted, corrected
(int-normalised code matching), completed, and committed.

## Findings

| ID | Sev | File | Description | Status |
|---|---|---|---|---|
| L1 | P0 | `src/cropcast/panel.py` | Nine non-country areas sat inside the claimed "207 countries". "China" (351) is an exact sum of four economies that are themselves scored, and both it and "China (excluding intra-trade)" (265) entered the median RelMAE and the win-rate denominator; seven dissolved states contaminated the training set | **fixed** |
| L2 | P1 | `tests/test_evaluate.py` | The leakage tripwire — the project's headline safety claim — was tautological and never touched the evaluation engine. A real injected leak left the suite 122/122 green | **fixed** |
| L3 | P1 | `src/cropcast/report.py` | Two committed derived artifacts (per-country CSV, both PNG charts) carried no FAO attribution, which the CC BY 4.0 terms mandate in a set format | **fixed** |
| L4 | P2 | `src/cropcast/report.py` | The §4.2 pair-construction exclusion reasons (`missing_target`, `missing_covariate`, …) are computed and enforced but never rendered, so the AR-vs-FULL country-count gap is unexplained in the report itself | logged |
| L5 | P3 | `src/cropcast/load.py` | FAOSTAT provenance flags are parsed but not gated on; 2024 carries materially more estimated/`X` values than 2023 (119 official vs 153), which is invisible in the report | logged |

**Count: 5 found — 3 fixed (all P0/P1), 2 logged (P2/P3, not fixed per protocol).**

## L1 (P0, fixed) — aggregates and dissolved states inside the "207 countries"

`_split_off_aggregates` dropped only Area Code >= 5000. Against the real snapshot that leaves
**215** sub-5000 areas, of which **13** are not countries. Nine passed the 12-valid-year gate
and were therefore inside the published 207:

```
   code name                             validyrs lastyr in panel(>=12)
    351 China (roll-up)                        64   2024           True
    265 China (excl intra-trade)               39   2024           True
     15 Belgium-Luxembourg                     39   1999           True
     51 Czechoslovakia                         32   1992           True
     62 Ethiopia PDR                           32   1992           True
    186 Serbia and Montenegro                  14   2005           True
    206 Sudan (former)                         51   2011           True
    228 USSR                                   31   1991           True
    248 Yugoslav SFR                           31   1991           True
```

**The China roll-up is a literal double-count, proven arithmetically.** Area 351's value equals
`China, mainland (41) + Taiwan (214) + Hong Kong (96) + Macao (128)` — all four of which are
themselves in the panel — in **64 of 64 years**, ratio exactly 1.000000:

```
  1995: China(351)=    19,012,864  sum(parts)=    19,012,864  ratio=1.000000
  2015: China(351)=    60,194,161  sum(parts)=    60,194,161  ratio=1.000000
  2024: China(351)=    84,328,729  sum(parts)=    84,328,729  ratio=1.000000
```

**It reached the published numbers, not just the panel.** From the run state that produced
`reports/results.md`:

```
AR h=3 ridge: 200 countries scored
   CONTAMINATING AREAS PRESENT IN SCORES: ['China', 'China (excluding intra-trade)']
      China                            RelMAE=0.8351  pairs=5
      China (excluding intra-trade)    RelMAE=0.5138  pairs=5
```

Both series run to 2024, so they produced test pairs at the h=3 origins (2017–2021) and sat in
the median and the win-rate denominator. The seven dissolved states end by 2011 and produced
**no** test pairs — they contaminated only the pooled training set. Their successors are all in
the panel, and none overlaps its successors in any year (checked: 0 overlapping years), so they
are not same-year double-counts — but a "per-country" panel that contains the USSR is still
wrong, and the fix is the same deny-list.

**On the "documented limitation" defence.** `DECISIONS.md` (2026-07-15) and the README did log
the China nesting as a known limitation, "untangling those is out of scope". That disclosure is
why this is graded a contaminated-result P0 rather than a fabrication, but it does not clear it:

1. The fix is a 13-entry deny-list, so the stated reason for not fixing (cost) was false.
2. The disclosure covered only the China nesting. It never mentioned the seven dissolved
   states, the `China (excluding intra-trade)` series, or the four EU
   `(excluding intra-trade)` aggregates — so it understated the actual contamination.
3. "207 countries" is stated as a country count in the README, the pitch, and the report. It
   was not one. A limitation note does not make a false count true.

**Not a bug (checked).** France's overseas departments (French Guiana, Guadeloupe, Martinique,
Réunion) appear in the area list but have **no data at all** for item 1882, so there is no
France roll-up to untangle. The four China reporting economies are genuine separate entities
and are deliberately kept.

**Fix.** Deny-list of 13 area codes, excluded *and counted*
(`noncountry_areas_excluded` / `noncountry_observations_excluded`) so the panel reconciliation
still balances. Codes are parsed to `int` before matching (matching `_is_aggregate_area_code`),
so a zero-padded code cannot silently re-contaminate the panel. The new `PanelReport` fields are
required rather than defaulted, so a stale `run_state.json` fails loud instead of rehydrating
with wrong counts. Regression tests added and observed failing first. Commit `ed6e6ad`.

## L2 (P1, fixed) — the leakage tripwire was tautological

The build plan makes this load-bearing: §2.3 "leakage-free by construction, **and by test**";
§8 "a constructed case where a training pair's target postdates the origin **must raise**"; the
BUILD_REPORT pitch: "Everything is enforced by tests: a leakage tripwire". The test carrying
that claim was:

```python
train, test = split_train_test(pairs.frame, origin)
assert (train["target_year"] <= origin).all()
```

`split_train_test` is *defined* as `frame[frame["target_year"] <= origin]`. The assertion checks
the predicate the function just applied — it cannot fail, and it never calls the evaluation
engine.

**Demonstrated by mutation.** Replacing the engine's split with `train = frame` — training every
model on every pair, including targets years past each origin, a textbook leak:

```
mutation applied: training set now includes FUTURE target years
........................................................................ [ 59%]
..................................................                       [100%]
```

All 122 tests passed.

**The real code is not leaking** (see the Attack 2 evidence below) — this is a missing guard, not
an active bug, hence P1 rather than P0.

**Fix.** A tripwire that spies on what `evaluate()` actually passes to `fit()`. The fixture
series is constructed so each pair's target growth encodes its own target year (1-year
log-growth in year `t` is exactly `(t-2000)/1000`, so at h=1 the target decodes to
`round(g*1000)+2000`), letting the test recover exact target years from the raw `y` vectors the
engine really received. Against the same mutation it now fails:

```
LEAK: at origin 2015 the engine trained on a pair whose target year is 2020
array([2004, ..., 2015, 2016, 2017, 2018, 2019, 2020])
```

It also covers "fitted statistics come from that origin's training pairs only": the scaler lives
inside the estimator that receives exactly that vector. Commit `6ab38fa`.

## L3 (P1, fixed) — committed derived artifacts carried no FAO attribution

`reports/results.md` carries FAO's mandated citation correctly. The other two committed
artifacts did not: `reports/results_by_country.csv` opened straight onto
`feature_set,horizon,model,area,rel_mae,n_pairs`, and neither PNG contained the bytes `FAO`
anywhere.

Graded **P1, not P0**. CC BY 4.0 §3(a)(2) permits satisfying attribution "in any reasonable
manner based on the medium, means, and context", explicitly including by reference, and the repo
attributes FAO in `NOTICE`, the README, and the sibling `results.md` that names both files. So
this is a real gap rather than a clear breach. It is still worth closing: the charts in
particular travel detached from the repo (embedded in a README, pasted into slides), which is
exactly the context the condition speaks to, and stamping them costs nothing.

**Fix.** The CSV opens with `#` comment lines carrying the mandated citations (data rows
unchanged; still parses with `pandas.read_csv(..., comment="#")`, now documented in the report's
Files section); both charts carry a source/licence footer. Commit `8b85351`.

## L4 (P2, logged) — pair-construction exclusions are enforced but never shown

`features.build_pairs` classifies every invalid candidate pair under exactly one named reason
(`missing_target`, `missing_base`, `missing_ar_lag`, `missing_covariate`,
`nonpositive_covariate`) and `PairReport.check()` raises if they don't sum — the §4.2 accounting
is real and enforced. But `report.py` renders only the *evaluation*-layer reconciliation, whose
"Constructed" column counts valid test pairs at the evaluation origins. The construction-layer
reasons never reach the reader, which is why the AR (≈200) vs FULL (≈189) country-count gap is
explained only in BUILD_REPORT prose rather than shown as counts.

Logged, not fixed: the DoD's reconciliation identity ("constructed = evaluated + exclusions by
named reason") *is* present at the evaluation layer with named reasons, and no number is wrong —
this is a reporting-completeness gap. Recommend rendering the `PairReport` counts in a future
pass.

## L5 (P3, logged) — FAOSTAT provenance flags are not surfaced

`load.py` parses the `Flag` column and deliberately does not gate on it (documented). Worth
knowing: the 2024 edge is more heavily FAO-estimated than earlier years —

```
  2022: {'A': 155, 'X': 25, 'E': 20}
  2023: {'A': 153, 'X': 29, 'E': 18}
  2024: {'A': 119, 'X': 46, 'E': 34}
```

`A` = official, `E` = estimated, `X` = from an international organisation. 2024 is a real
FAOSTAT year (below), but ~38% of its values are FAO estimates rather than official figures, and
2024 is a target year for the h=3 headline. This is FAO's estimation, not CropCast's — no
fabrication — but a reader would reasonably want it noted. Recommend a limitation line.

---

## Result deltas (old → new)

The L1 fix changes the numbers, so the pipeline was re-run end to end (`python tasks.py smoke`)
and `reports/`, README, BUILD_REPORT and WALKTHROUGH were regenerated/updated from the new
report. **The re-run used the same cached 2026-07-15 snapshot** (the fetch cache fast-path hit;
identical SHA-256s, access date still 15 July 2026), so these deltas isolate the fix rather than
mixing in a FAOSTAT revision.

**Panel**

| Quantity | Old (b3202b8) | New | Note |
|---|---|---|---|
| Countries in panel | 207 | **198** | the 9 contaminating areas removed |
| Countries considered | 215 | **202** | 13 non-country areas filtered before the gate |
| Excluded for < 12 valid years | 8 | **4** | the 4 EU "excl. intra-trade" aggregates now filtered as non-countries; the 4 remaining are French Guiana/Guadeloupe/Martinique/Réunion |
| Regional aggregates (≥ 5000) removed | 68 | 68 | unchanged |
| Nested/dissolved areas removed | — | **13** (352 obs) | new counter |
| Valid observations in panel | 11,760 | **11,427** | −333 |
| Missing / nonpositive | 0 / 123 | 0 / 123 | unchanged |

Panel reconciliation re-derived by hand on the new run:
`3392 + 352 + 0 + 123 + 11427 + 4 = 15298 = total` ✓.

**Headline (spec §4.6 — gradient boosting, FULL, h=3)**

| | Old | New |
|---|---|---|
| Median RelMAE | 0.946 | **0.959** |
| Win rate | 59.8% | **56.4%** |
| Countries scored | 189 | **188** |

**Horizon 3, all models** (median RelMAE, win rate)

| Model | AR old | AR new | FULL old | FULL new |
|---|---|---|---|---|
| drift | 1.175 (36.0%) | 1.182 (35.9%) | 1.164 (37.0%) | 1.164 (37.2%) |
| **ridge** | 0.806 (71.5%) | **0.805 (71.2%)** | 0.807 (71.4%) | **0.808 (71.3%)** |
| gradient boosting | 0.915 (61.5%) | 0.896 (60.6%) | 0.946 (59.8%) | 0.959 (56.4%) |
| mlp | 0.852 (68.5%) | 0.842 (69.7%) | 0.815 (67.2%) | 0.830 (68.1%) |
| countries | 200 | 198 | 189 | 188 |

**Per-target-year, headline model** (pooled RelMAE): 2020 1.849 → **1.945**; 2021 0.625 →
0.679; 2022 0.692 → 0.766; 2023 0.679 → 0.698; 2024 0.805 → 0.906.

**Reconciliation**: still balances for all 30 model × horizon × feature-set combinations, with
constructed test pairs falling as expected (AR h=1 999 → 989; AR h=3 998 → 988; FULL h=3
943 → 938).

**Every qualitative conclusion survives**, which is the main reason this is a corrected number
rather than a retracted claim:

* Ridge is still the best model at h=3 (0.808 FULL), still ~19% below persistence, still ~71%
  win rate — the README's headline "71%" and "0.81" are unchanged.
* Drift is still worse than persistence at every horizon and feature set.
* AR ≈ FULL still holds (0.805 vs 0.808) — the covariates still add nothing.
* The MLP is still not the winner.
* 2020 is still the COVID outlier — now more starkly (1.945 vs 1.849).

The designated-headline model (gradient boosting) moved most (0.946 → 0.959). It is tempting to
say it was "flattered by China", but the decomposition does not support that, so it is worth
stating what actually happened. For FULL/h=3, exactly one scored country disappears
(`old − new = {China}`; `new − old = {}`):

* **Scored-set effect** — dropping China from the *old* per-country scores moves the median only
  0.9463 → **0.9482** (+0.0019).
* **Training-set effect** — the other +0.011 comes from the pooled model being retrained without
  the contaminated areas' pairs. All 188 shared countries' scores changed, and near-symmetrically
  (93 worse, 95 better; mean change −0.0056). The median is an order statistic, so a
  roughly-balanced reshuffle can still move it.

So this is not "one flattering country removed" — it is a genuinely different pooled fit. The
direction of any single model's move is not something this review can attribute to a clean
cause, and no claim here does. What matters is that the contaminated inputs are gone.

Related and worth noting for the write-up: at FULL/h=2 gradient boosting now scores exactly
1.000 (50.0%) — a dead heat with "copy the old value" — and at FULL/h=1 it is 1.034, worse than
persistence. The spec-designated headline model is not the best one, and reporting that
faithfully is the project's whole thesis.

---

## Attack-list evidence (items cleared)

**1. Area contamination.** *Finding L1 (P0).* See above. The `207 / 215 considered / 68
aggregates / 8 gate-excluded` figures all reproduce exactly from the raw snapshot at `b3202b8`.
Note the 8 "countries excluded for < 12 valid years" are themselves *not countries*: the four EU
`(excluding intra-trade)` aggregates plus French Guiana, Guadeloupe, Martinique and Réunion
(the latter three have zero valid years for this item).

**2. Leakage.** *Cleared on the real path; the guard was missing (L2).* Manual spot-check on the
real panel, h=3, dumping the actual training set at every origin:

```
h=3 origins=(2017, 2018, 2019, 2020, 2021)  -> target years [2020, 2021, 2022, 2023, 2024]
  origin 2017: train n= 9078 max(target_year)=2017 (must be <= 2017) OK=True | test n=199 target_year set=[2020]
  origin 2018: train n= 9276 max(target_year)=2018 (must be <= 2018) OK=True | test n=200 target_year set=[2021]
  origin 2019: train n= 9474 max(target_year)=2019 (must be <= 2019) OK=True | test n=200 target_year set=[2022]
  origin 2020: train n= 9673 max(target_year)=2020 (must be <= 2020) OK=True | test n=200 target_year set=[2023]
  origin 2021: train n= 9873 max(target_year)=2021 (must be <= 2021) OK=True | test n=199 target_year set=[2024]
```

No training pair's target year exceeds its origin at any origin; test pairs are exactly
`(c, T, h)` and their targets are strictly in the future. Training sets grow monotonically as
the origin rolls, as they must. Every model is constructed fresh per origin
(`spec.factory()` inside the origin loop), and each sklearn model is a `Pipeline` whose
`StandardScaler` is fit inside `fit()` on that origin's training matrix only — no statistic
crosses origins. The MLP's internal early-stopping split is random *within* the training window
and never sees test data (documented in §4.4).

**3. Metric fidelity.** *Cleared.* RelMAE was re-derived by an independent implementation
written from the spec text (own rolling-origin loop, own Ridge pipeline, own error sums) and
compared against the published per-country CSV for AR/h=3/ridge:

```
  Vanuatu                          hand=0.974516  published=0.974516  diff=2.60e-07
  United States of America         hand=0.656998  published=0.656998  diff=1.15e-07
  Brazil                           hand=0.693025  published=0.693025  diff=1.02e-07
  Kenya                            hand=0.894748  published=0.894748  diff=4.73e-07
  countries compared: 200  max|diff| = 4.973e-07     (CSV is rounded to 6dp)
  median RelMAE  hand=0.8058  published=0.806
  win rate       hand=71.5%   published=71.5%
```

Confirmed: ratio of error **sums** over identical pairs; level space (dollars); persistence
denominator is `|X(t) − X(t+h)|`; median and win rate are over **countries** (n=200), not pairs
(n=998). Degenerate denominators are excluded via `denom == 0` and counted under
`constant_series` (no country triggered it on real data; the path is covered by a synthetic
test). **No off-by-h in the year breakdown**: `rolling_origins` gives origins 2017–2021 for
h=3, `_make_pair` sets `target_year = t + h`, and the breakdown keys on `target_year` — so
"2020 at h=3" is genuinely origin 2017, as claimed.

**4. Definition drift.** *Cleared apart from L4.* Features match §4.2 exactly: `a1 = lnX(t) −
lnX(t−1)`, `a2 = lnX(t−1) − lnX(t−2)`, `a3 = lnX(t−2) − lnX(t−3)`; FULL adds the same three
1-year log-growth lags for the production index and pesticide use (9 features). Baselines match
§4.3 exactly: persistence `ĝ = 0`; drift `ĝ = h × mean(a1,a2,a3)` (and `Drift` reads only the
first three columns, so it is identical under AR and FULL — correct). Levels are recovered as
`X̂ = X(t)·exp(ĝ)` per §4.4. Completeness gate is ≥ 12 valid years per §4.1, with excluded
countries listed with their counts. One benign deviation: `rolling_origins` additionally
requires `T − 3 >= year_min` (three years of history), which §4.5 does not state; with a
1961–2024 window it never binds.

**5. Units and items.** *Cleared.* Across the whole 1961–2024 window the selected series has
exactly one unit, one item code and one element code — no mixing:

```
  distinct units: ['1000 USD'] | distinct item_code: ['1882']
  distinct element: ['Export value'] | element_code: ['5922']
  units per year all identical? -> True
```

Magnitudes are sane for "1000 US$" (2023): USA 171.0 bn, Brazil 146.7 bn, Netherlands 125.8 bn,
China mainland 68.1 bn, Vanuatu 0.02 bn — consistent with the Netherlands being a top-two
agricultural exporter and with Vanuatu being tiny, i.e. the scale story the project tells.

**6. Numbers trace.** *Cleared at `b3202b8`, then invalidated by the L1 fix and regenerated
(see deltas below).* Every number in the README and BUILD_REPORT was traced to
`reports/results.md`: the h=3 FULL table (drift 1.164/37.0%, ridge 0.807/71.4%, gb 0.946/59.8%,
mlp 0.815/67.2%), "0.806 (AR) vs 0.807 (FULL)", "≈0.92 at one year" (ridge h=1: 0.927 AR /
0.919 FULL), the 2020=1.849 / 2021–24 = 0.625, 0.692, 0.679, 0.805 breakdown, 207/215/8/68,
11,760/0/123, and all 30 reconciliation rows. No hand-typed drift was found. One loose
paraphrase: the README's "versus ~0.7 for 2021–2024" rounds a 0.625–0.805 range.

**7. Reconciliation as enforcement.** *Cleared.* `ReconciliationError` really fires — there are
existing negative tests that construct unbalanced reports and assert the raise, at all three
layers: `test_panel.py::test_reconciliation_error_when_counts_do_not_balance` (`PanelReport`),
`test_evaluate.py::test_reconciliation_error_when_counts_do_not_balance` (`EvalReport`), and
`PairReport.check` is exercised via `build_pairs`. Confirmed by mutation: deleting the `raise`
from each `check()` makes the corresponding negative test fail, so the guard is load-bearing and
not a printed line (evidence below). Note the honest limit: at the evaluation layer the identity is close to
true by construction (every non-excluded test pair is appended to `records`), so it is a
tripwire against future refactors rather than a discriminating check on today's numbers.

**8. Edge behaviour.** *Cleared.* **2024 is not a ragged edge**: 199 areas report 2024 vs 200 for
2023, so origins are not silently shrinking (the single-pair difference at origins 2017 and 2021
is one country's series ending, and is visible as 199/200 test pairs above). It is a real
FAOSTAT year, though more heavily estimated (L5). **Internal gaps** are handled correctly: the
panel carries only valid years, and `_classify` tests dict membership per required year, so a
pair spanning a gap is excluded under a named reason rather than silently interpolated — 6
panel-eligible areas have non-contiguous years (Faroe Islands, Libya, Maldives, Qatar,
Tuvalu, …). **Countries entering mid-window** are handled: candidate origins run over each
country's own span (`years[0]+3 .. years[-1]−h`), so a late entrant simply contributes fewer
pairs (e.g. Qatar from 1972, Tuvalu from 1977). **Nonpositive values**: exactly 123, all of them
zeros, no negatives, spread over 1961–2013 — matching the "123 nonpositive excluded, zero
imputed" claim; `missing = 0` also reproduces. **All-constant series**: none occur on real data;
the zero-denominator path is exercised synthetically and the country is excluded and counted.

---

## Verification

- Gate green at every commit (`python tasks.py check`: ruff + ruff-format + mypy-strict +
  pytest). Before: 122 passed, 100% line+branch on `src/`. After: **127 passed, 100%
  line+branch**, ruff/mypy clean.
- Each fix has a regression test that was **observed failing first**:
  `test_nested_rollup_and_dissolved_areas_are_excluded_and_counted` and
  `test_noncountry_filter_survives_zero_padded_area_codes` (fail on `b3202b8`'s filter);
  `test_leakage_tripwire_engine_never_trains_on_a_future_target` (fails against an injected
  leak that the old suite passed 122/122); `test_country_csv_carries_fao_attribution`.
- Pipeline re-run end to end on the real snapshot after the fixes; `reports/` regenerated;
  README, BUILD_REPORT, WALKTHROUGH and DECISIONS updated from the new report.
- Three commits: `ed6e6ad` (L1), `6ab38fa` (L2), `8b85351` (L3), plus the docs/report commit.

**Closing count: 5 findings — 1 P0, 2 P1, 1 P2, 1 P3. All 3 P0/P1 fixed with regression tests;
the P2/P3 logged, not fixed, per protocol.** Nothing was published; the stop condition holds.
