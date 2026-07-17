# Independent audit of the four "fix" commits

**Verdict: CORRECT-WITH-FIXES-APPLIED.**

Three of the four audited commits are **confirmed correct against the real FAOSTAT data**:
`ed6e6ad` (deny-list), `6ab38fa` (leakage tripwire), `8b85351` (FAO attribution). The fourth,
`fe71822` (year-window clip), applies its clip correctly but shipped with a **false documented
claim** — an empty window did *not* fail loud via `CompletenessError`; it raised a bare
`KeyError: 'area'`. That is fixed in `af8e166` with regression tests observed failing first.

**No result changed.** No headline number moved; `reports/` was not regenerated (justified below).

This audit was performed against the same bytes the build used: the cached TCL snapshot's
SHA-256 is `0598c7ac2ee797fc411ab50e396e9fd5b75f4094b7b539f6c16ea19da0eb94ef`, matching
`docs/DATA_SOURCES.md` exactly. All real-data checks ran in scratch scripts outside the repo;
nothing from them is committed.

---

## Findings

| ID | Severity | File / commit | Description | Status |
|---|---|---|---|---|
| AF1 | **P1** | `src/cropcast/panel.py` / `fe71822` | An empty year window raised `KeyError: 'area'`, not the `CompletenessError` promised by both the commit message and `docs/DECISIONS.md` (2026-07-16). Reachable from `CROPCAST_YEAR_MIN` / `CROPCAST_YEAR_MAX` by a plain typo. | **Fixed** (`af8e166`) |
| AF2 | P3 | `README.md` | Plan §4.6 says "the headline README claim is h=3, FULL features, gradient boosting". The README's *Headline* leads with Ridge (0.81 / 71%). Gradient boosting is present and correct in the README table, and `docs/BUILD_REPORT.md` explicitly labels the designated §4.6 headline. Numbers are honest; only the emphasis deviates. | Logged — pre-existing, outside the four audited commits |
| AF3 | P3 | `docs/DATA_SOURCES.md`, `docs/BUILD_REPORT.md` | Docs give the unit as `1000 US$`; the real bulk file spells it `1000 USD`. Cosmetic — FAO's own UI uses `US$`. | Logged |
| AF4 | — | recommendation | The requested runtime nested-aggregate guard was **not** added: its stated condition ("if the deny-list needs new entries") did not fire — A1 proves the list complete for this snapshot. The underlying risk is real but *future*-facing. See "Recommendation" below. | Logged for decision |

**Count: 4 found (1 × P1, 2 × P3, 1 recommendation) / 1 fixed / 3 logged.**

---

## A1 — Deny-list completeness (the highest-priority check)

**Result: the committed 13 are complete and correct. No contamination remains. No 14th nested
aggregate exists in this snapshot.**

Derived independently from the real TCL area list (item 1882, `Export value`), by three methods
that do not depend on the deny-list:

### (i) Exact roll-up search — MILP, not a bounded guess

For each of the 215 sub-5000 areas, I asked an exact question: does a binary vector `x` over the
*other* areas satisfy `Σ xᵢ·vᵢ(t) = v_P(t)` for **every** year the parent reports? Solved with
HiGHS (`scipy.optimize.milp`), so each parent is either matched or **proven infeasible** — this
is a complete search, not a sampled one. Rows were normalised by the parent's own value per year
(so tolerance is relative, 1e-6, regardless of economy size). Prefilter used only a *sound*
necessary condition: all export values are > 0, so any member of an exact sum must satisfy
`vᵢ(t) ≤ v_P(t)` in every shared year.

**Exactly one roll-up exists in the entire sub-5000 area set:**

```
351 'China'  ==  41 'China, mainland' + 96 'China, Hong Kong SAR'
              + 128 'China, Macao SAR' + 214 'China, Taiwan Province of'
matched across all 64 years (1961-2024); max relative deviation 3.856e-10
```

It is already denied. **No 14th nested aggregate.** The claim in `ed6e6ad` that 351 equals its
four parts "in all 64 years" is verified to the cent (diff `+0.000000` at 1961/1990/2010/2024).

### (ii) Dissolved states — by a name-independent signal

Name patterns can lie, so the completeness check used the structural signal instead: **a
dissolved state's series stops.** Among all areas the deny-list *keeps* and that pass the
12-valid-year gate, exactly one ends before 2024:

| code | valid yrs | last | name | verdict |
|---|---|---|---|---|
| 157 | 63 | 2023 | Nicaragua | real country, ragged edge — **not** a dissolved state |

Every other kept, gated area runs to 2024. **No missed dissolved state.**

I specifically tested the hypothesis that FAOSTAT carries more former states than the seven
listed — Netherlands Antilles (former), Yemen Ar Rp, Yemen Dem, Pacific Islands Trust Territory.
**Disproven:** none is present in this TCL snapshot at all (`Yemen` (249) runs 1961–2024 as a
single series).

### (iii) Census arithmetic — independently reproduces 207 → 198

| quantity | derived | `reports/results.md` |
|---|---|---|
| sub-5000 areas in snapshot | 215 | — |
| pass 12-year gate (pre-deny-list) | **207** | the old, contaminated count |
| denied and passing the gate | 9 | — |
| denied but already dropped by the gate | 4 | — |
| countries considered (215 − 13) | **202** | 202 |
| fail the gate | 4 | 4 |
| **countries in panel** | **198** | **198** |

The 207 → 198 change is exactly the 9 non-countries that were passing the gate. The four EU
"(excluding intra-trade)" aggregates were indeed already dropped by the gate — "excluded by
intent rather than by luck", as the commit says.

### My derived non-country set vs the committed 13

Every committed code is present in the snapshot, correctly named, and genuinely not a country.
Nothing is missing; nothing is wrongly excluded.

| code | real FAOSTAT name (from snapshot) | evidence | valid yrs | last | gate | in committed 13? |
|---|---|---|---|---|---|---|
| 351 | China | **MILP: = 41+96+128+214, all 64 yrs, dev 3.9e-10** | 64 | 2024 | PASS | yes |
| 265 | China (excluding intra-trade) | derived aggregate (name) | 39 | 2024 | PASS | yes |
| 15 | Belgium-Luxembourg | dissolved 1999; both successors present (255, 256) | 39 | 1999 | PASS | yes |
| 51 | Czechoslovakia | dissolved 1992; Czechia (167) + Slovakia (199) present | 32 | 1992 | PASS | yes |
| 62 | Ethiopia PDR | dissolved 1993; Ethiopia (238) + Eritrea (178) present | 32 | 1992 | PASS | yes |
| 186 | Serbia and Montenegro | dissolved 2006; Serbia (272) + Montenegro (273) present | 14 | 2005 | PASS | yes |
| 206 | Sudan (former) | partitioned 2011; Sudan (276) + South Sudan (277) present | 51 | 2011 | PASS | yes |
| 228 | USSR | dissolved 1991; successors present | 31 | 1991 | PASS | yes |
| 248 | Yugoslav SFR | dissolved 1992; successors present | 31 | 1991 | PASS | yes |
| 261 | European Union (12) (excluding intra-trade) | derived aggregate (name) | 1 | 1994 | dropped | yes |
| 266 | European Union (15) (excluding intra-trade) | derived aggregate (name) | 9 | 2003 | dropped | yes |
| 268 | European Union (25) (excluding intra-trade) | derived aggregate (name) | 3 | 2006 | dropped | yes |
| 269 | European Union (27) (excluding Croatia) (excluding intra-trade) | derived aggregate (name) | 6 | 2012 | dropped | yes |

**My derived set == the committed 13. Difference: none.**

- (a) Non-country not in the deny-list that passes the gate → **none**. No contamination remains.
- (b) Deny-list code that is a real country, or absent from the snapshot → **none**. All 13 present.
- (c) Identities match FAOSTAT's real area names → **all 13 verified** (A2 below).

Note the dissolved states are correctly identified as *former states*, not as sums: each ends
before its successors begin, so no subset-sum relation exists (nor should one) — which is why the
name/temporal evidence, not the MILP, is the right basis for those entries.

## A2 — Area-code identity

Every one of the 13 codes names exactly what its comment claims, verified against the snapshot's
own `Area` strings. **Zero mismatches** — no code excludes the wrong thing. (Full mapping in the
table above; the comment for 269 reproduces FAOSTAT's full label including "(excluding Croatia)".)

## A3 — Item identity

**Confirmed.** `discover_aggregate_item()` selects `'Crops and livestock products'`, which carries
item code **1882** in the real data — a genuine FAOSTAT row, not a hand-sum.

- **One element** across the whole span: `Export value` only (element code **5922**).
- **One unit** across the whole span: `1000 USD` only (see AF3 on the `US$` spelling).
- **Span:** 1961–2024, 15,298 rows.
- **Correctly scoped:** item 1882 is strictly below `Total Merchandise Trade` (code 10) —
  Brazil 2020: 85.1M vs 209.9M; USA 2020: 147.7M vs 1,431.6M; France 2015: 61.0M vs 506.3M —
  confirming it is agriculture-only, and the reason code 10 is correctly rejected as too broad.
- **Is a grand total:** exceeds every individual sub-item (Brazil 2020: 85.1M vs largest
  component "Food Excluding Fish" 72.9M).

The "cleaner than the 2024 hand-sum" claim rests on this, and it holds: the pipeline selects one
FAO-provided aggregate row in one unit, and never sums across items.

## A4 — Coverage / ragged edge

| fact | value |
|---|---|
| min year with non-null values | **1961** |
| max year with non-null values | **2024** — *not 2026; 2026 is the access date* ✅ |
| sub-5000 areas reporting, 2019–2023 | 200 each year |
| sub-5000 areas reporting, 2024 | **199** |
| the single area missing in 2024 | Nicaragua (157) |
| h=3 origins | 2017–2021 → target years 2020–2024 |

**2024 is not a material ragged edge** (one area fewer than 2023) and it **does not change the
origin set**: `year_max` is 2024 because 199 areas report it, so h=3 origins remain 2017–2021.
The one-area shortfall is already *visible* in the committed report — `results.md` shows 187
pairs at target year 2024 vs 188 at 2021–2023. No undocumented behaviour. Not a finding.

**Estimate share (the snapshot does carry a Flag column** — `A` official, `E` estimated,
`X` international-organisation figure):

| year | A (official) | E (estimated) | X (int'l org) | non-official share |
|---|---|---|---|---|
| 2023 | 153 | 18 | 29 | 23.5% |
| **2024** | **119** | **34** | **46** | **40.2%** |

So the h=3 headline's far target year is ~40% non-official versus ~24% a year earlier. This is
**already logged** as `L5` in `docs/REVIEW_LOGIC.md` ("2024 carries materially more estimated/`X`
values than 2023 (119 official vs 153), which is invisible in the report") — my independent
counts reproduce its figures exactly. Disclosed, not a new finding.

---

## B1 — The leakage tripwire genuinely bites

**Proven, not taken on trust.** I applied the exact mutation the commit claims to catch, chosen to
be the *hardest* case: leave `split_train_test` untouched and make the **engine** bypass it, so
only an engine-level tripwire can notice.

```python
# src/cropcast/evaluate.py, _evaluate_one()
_train_unused, test = split_train_test(frame, origin)
train = frame  # AUDIT MUTATION B1 — textbook leak: train on the whole frame
```

Result — **the tripwire went red with precisely the intended diagnosis**:

```
FAILED tests/test_evaluate.py::test_leakage_tripwire_engine_never_trains_on_a_future_target
E  AssertionError: LEAK: at origin 2015 the engine trained on a pair whose target year is
   2020 — that value was not observable at the origin.
E  assert 2020 <= 2015
   training target years decoded from the engine's own y vector:
   [2004 ... 2019, 2020, 2004 ... 2019, 2020]
```

**Full suite under the mutation: 126 passed, 1 failed — the failure is the new tripwire, and
nothing else.** That single data point confirms both halves of the commit's claim at once: the
tripwire catches the leak, and *every other test in the suite is blind to it* — including the old
`split_train_test` assertion, now honestly renamed `test_split_train_test_contract` and annotated
as the helper-contract test it always was. The tautology is gone; the guarantee is real.

Mutation reverted; working tree clean; nothing committed from it.

## B2 — Reconciliation is enforced, not printed

**Confirmed** by construction at runtime:

- `noncountry_areas_excluded` / `noncountry_observations_excluded` are **required** — omitting
  either raises `pydantic.ValidationError` (`missing`). A stale `run_state.json` fails loud rather
  than rehydrating with wrong counts, as the commit claims.
- `noncountry_observations_excluded` **is inside** `PanelReport.check()`'s accounting sum: a report
  balanced only *because* of it passes, and zeroing just that field raises
  `ReconciliationError: panel reconciliation failed: 90 accounted != 100 total observations`.
- A deliberately unbalanced report raises. `check()` can and does fire.

## B3 — Year-clip applies before counting → **AF1 found here**

**The clip itself is correct.** With a `[2004, 2011]` clip over a 3-area fixture, every count
reflects the clip — proving it precedes the aggregate split, the non-country split, validity, and
the completeness gate:

| count | value | expected if clip precedes counting |
|---|---|---|
| `total_observations` | 24 | 3 areas × 8 yrs = 24 ✅ |
| `aggregate_observations_excluded` | 8 | 8 ✅ |
| `noncountry_observations_excluded` | 8 | 8 ✅ |
| window | 2004–2011 | ✅ |

`check()` reconciles on the clipped window, and a clip that leaves data but starves the gate
raises `CompletenessError` correctly.

**But the empty-window claim was false (AF1, P1).** Both `fe71822`'s message and
`docs/DECISIONS.md` (2026-07-16) state an empty window "continues to fail loud via the existing
`CompletenessError`". All three empty-window shapes instead raised a bare `KeyError: 'area'` at
`panel.py:280`:

```
year_min=3000  /  year_max=1900  /  [2025, 2030]   ->  KeyError: 'area'
  build_panel -> _split_off_aggregates
  return countries, len(aggregates), int(aggregates["area"]...)
                                         ~~~~~~~~~~^^^^^^^^
```

**Root cause.** `Series.map` over an *empty* column returns an empty Series of dtype `object`, not
`bool`. `frame[non_bool_series]` is **column** selection, not row filtering — so the split got back
a frame with *no columns at all*, and `aggregates["area"]` raised. It never returned a silently
empty panel (the worst outcome), but it did not fail the documented way, and the error named
nothing useful.

This is attributable to `fe71822`: before the clip, `selected` could only be emptied via a bogus
`item_override`; applying the clip made an empty frame reachable from documented, user-facing
settings — turning a latent trap into a live one on the very path the commit was describing.

**Fixed** in `af8e166`: `_bool_mask` coerces both area filters to a genuine boolean mask, and
`build_panel` raises `CompletenessError` naming the requested window. Four regression tests
(three window shapes + a direct column-preservation check on the splits) were **observed failing
with `KeyError: 'area'` before the fix** and pass after.

## B4 — Attribution travels

**Confirmed on the real committed artifacts.**

- `reports/results_by_country.csv` opens with `#` comment lines carrying FAO's mandated citation
  for all three domains, plus a no-endorsement line.
- The body still parses: `pandas.read_csv(..., comment="#")` → **5,790 rows**, 6 columns,
  **198 distinct areas** (independently matching the derived country count).
- **Both** PNGs carry a visible footer — verified by *viewing* the images, not by grepping bytes
  (matplotlib renders text as glyph paths, so `strings` finds nothing even when the credit is
  plainly there; a byte-grep would have produced a false "missing"):
  `Data: FAOSTAT (accessed 15 July 2026). Licence: CC-BY-4.0. Chart: CropCast.`

Licence condition satisfied on every standalone-travelling artifact.

---

## C1 — Numbers trace

**Every headline figure in `README.md` and `docs/BUILD_REPORT.md` traces to `reports/results.md`.
No drift from the 207 → 198 change.** Spot-checks against the regenerated report:

| claim | source doc | `results.md` | ✓ |
|---|---|---|---|
| 198 countries | README, BUILD_REPORT | 198 | ✓ |
| 202 considered / 4 excluded / 68 aggregates / 13 nested-dissolved | BUILD_REPORT | same | ✓ |
| 11,427 valid obs; 0 missing; 123 nonpositive | BUILD_REPORT | same | ✓ |
| designated headline: gb h=3 FULL — 0.959, 56.4%, 188 | BUILD_REPORT | 0.959 / 56.4% / 188 | ✓ |
| ridge h=3 FULL 0.808 / 71.3% | README, BUILD_REPORT | 0.808 / 71.3% | ✓ |
| ridge AR 0.805 vs FULL 0.808 (ablation) | README, BUILD_REPORT | 0.805 / 0.808 | ✓ |
| drift 1.164 / 37.2%; mlp 0.830 / 68.1% | README | same | ✓ |
| 2020 = 1.95 vs 0.68–0.91 for 2021–24 | README, BUILD_REPORT | 1.945; 0.679/0.766/0.698/0.906 | ✓ |
| "~19% lower error" | README | 1 − 0.808 = 19.2% | ✓ |
| best model ≈ 0.92 at h=1 | BUILD_REPORT | ridge FULL h=1 = 0.921 | ✓ |

I also **recomputed the headline from the committed CSV independently of the report**: FULL, h=3,
gradient_boosting → median RelMAE **0.9595**, win rate **56.38%**, **188** countries. Matches.

## C2 — Gate on HEAD

Run before trusting any other claim, on the committed HEAD (`47e160c`):

```
ruff check      → Success: no issues found in 13 source files
ruff format     → clean
mypy            → clean
pytest          → 127 passed;  coverage 100.00% (972 stmts, 190 branches), gate needs 85%
```

**Green.** Re-run after the fix (`af8e166`): **131 passed, coverage 100.00%** — green at every commit.

---

## Result deltas

**None.** The AF1 fix cannot move a number: the real run applies no year clip, so `selected` is
never empty, and for a non-empty frame the mask was already boolean — `_bool_mask` is a no-op
there. Verified rather than assumed by rebuilding the panel from the cached snapshot on the
post-fix code:

| count | post-fix panel | `reports/results.md` |
|---|---|---|
| item | Crops and livestock products | same |
| window | 1961–2024 | same |
| countries included / considered / excluded | 198 / 202 / 4 | same |
| aggregate areas removed | 68 | same |
| nested-dissolved areas removed | 13 | same |
| valid observations | 11,427 | same |
| missing / nonpositive | 0 / 123 | same |

`reports/` therefore was **not** regenerated, and README / BUILD_REPORT need no update.

---

## Recommendation (AF4) — for the planning thread, not applied

The runtime nested-aggregate guard was **not** added, because its stated condition did not fire:
A1 proves the deny-list complete for this snapshot, so it needs no new entries.

The risk it targets is nevertheless real and worth a decision. My completeness proof is
**snapshot-specific** — it holds for SHA `0598c7ac…` and nothing else. FAOSTAT revises its area
list, so a future `cropcast fetch` could introduce a 14th nested aggregate that would silently
score, exactly the recurring maintenance risk both prior reviews flag and the README already
discloses ("a *newly added* nested area would not be caught automatically").

Two honest caveats on the guard as specified:

1. A general "equals the sum of others" test is subset-sum. The exact version used in this audit
   is a MILP over 215 areas and takes minutes — too slow for every run, and a cheap approximation
   would be the kind of check that *looks* like a guarantee without being one.
2. A **targeted** guard is cheap and sound, and I'd suggest it instead: assert on every build that
   (a) each denied code is still present in the snapshot, and (b) `351 == 41+96+128+214` still
   holds. That crashes loudly if FAOSTAT restructures its areas — the actual trigger for a new
   nested aggregate — without pretending to a completeness it cannot deliver at runtime.

Happy to implement either, or neither, on your call.

---

## Closing count

**Found 4 · Fixed 1 · Logged 3.**

| commit | verdict |
|---|---|
| `ed6e6ad` — exclude nested roll-ups / dissolved states | **CONFIRMED CORRECT** — deny-list complete and correct against the real snapshot; MILP proves no 14th aggregate; all 13 identities verified |
| `6ab38fa` — leakage tripwire exercises the real engine | **CONFIRMED CORRECT** — tripwire proven to bite under the leak mutation; 1 of 127 tests catches it, and it is the new one |
| `8b85351` — FAO attribution in CSV + charts | **CONFIRMED CORRECT** — citation present in the CSV and visibly on both charts; body still parses |
| `fe71822` — apply the year-window clip | **DEFECTIVE as committed → fixed** (AF1, P1). The clip is right; the documented empty-window behaviour was false. Fixed in `af8e166`. |

*Audited independently against the real FAOSTAT TCL snapshot (SHA-256 `0598c7ac…`, accessed
15 July 2026). Scratch analysis scripts were run outside the repository and are not committed.*
