"""Build the country-year export-value panel, with validity and completeness gates.

This turns the raw TCL trade rows into the clean panel the rest of the pipeline works
from. The rules follow the build plan (§4.1) and the project's fail-loud, never-fabricate
ethos:

* **Target series.** Export Value (1000 US$) of the total-agriculture aggregate item.
  The item is discovered by name (:func:`discover_aggregate_item`); if none exists we
  raise :class:`AggregateItemNotFoundError` rather than summing per-item rows (that unit-
  incompatible summing was a real failure of the 2024 project).
* **Per-country only.** FAOSTAT regional/economic-group areas (Area Code >= 5000) are
  excluded and counted. So are the nested/dissolved areas that sit *below* that cut — the
  "China" roll-up of its four reporting economies, the "(excluding intra-trade)" derived
  aggregates, and dissolved states (USSR, Czechoslovakia, ...) — so the analysis is genuinely
  per-country and no economy is double-counted. Both filters are counted; see docs/DECISIONS.md.
* **Window clip.** ``settings.year_min`` / ``settings.year_max`` (either optional) clip the
  panel to an inclusive year range before any counting; ``None`` uses the whole snapshot. A
  window that selects nothing raises :class:`CompletenessError` naming the window.
* **Validity.** An observation is valid iff its value exists and is > 0 (log-growth is
  undefined at zero; zero/negative values are excluded and counted, never patched).
* **Completeness gate.** A country enters the panel iff it has at least
  ``settings.min_valid_years`` valid years. Excluded countries are counted, not imputed.
* **Reconciliation.** Every observation is accounted for; the counts must balance or the
  build raises :class:`ReconciliationError`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import cast

import pandas as pd
from pydantic import BaseModel, ConfigDict

from cropcast.config import Settings
from cropcast.exceptions import (
    AggregateItemNotFoundError,
    CompletenessError,
    DenyListInvariantError,
    ReconciliationError,
    SchemaValidationError,
)

#: FAOSTAT element whose value is our forecasting target. The live TCL data spells it
#: "Export value" (lower-case v) — verified against the real file in step 11.
TARGET_ELEMENT = "Export value"

#: Area Code at or above which a FAOSTAT area is a regional/group aggregate, not a country.
AGGREGATE_AREA_CODE_MIN = 5000

#: FAOSTAT areas that sit *below* the 5000 aggregate cut but are still **not** individual
#: countries: within-country roll-ups and dissolved/former states. The >= 5000 rule alone
#: leaves these in a "per-country" panel, where they double-count (e.g. "China" is the sum of
#: mainland + Taiwan + Hong Kong + Macao, all four of which are also present) or resurrect a
#: state that no longer exists. Keyed by FAOSTAT Area Code (stable); the reason is for the
#: reader. Verified against the 2026-07-15 TCL snapshot (see docs/DECISIONS.md 2026-07-17).
#: Note: the four China reporting economies (mainland 41, Taiwan 214, Hong Kong 96, Macao 128)
#: are genuine separate entities and are deliberately **kept**; only the 351 roll-up is dropped.
_NON_COUNTRY_AREA_CODES: dict[int, str] = {
    351: "China — roll-up of mainland + Taiwan + Hong Kong + Macao (its four parts are kept)",
    265: "China (excluding intra-trade) — derived aggregate, not a country",
    261: "European Union (12) (excluding intra-trade) — derived aggregate",
    266: "European Union (15) (excluding intra-trade) — derived aggregate",
    268: "European Union (25) (excluding intra-trade) — derived aggregate",
    269: "European Union (27) (excluding Croatia) (excluding intra-trade) — derived aggregate",
    15: "Belgium-Luxembourg — dissolved 1999 (Belgium and Luxembourg are kept separately)",
    51: "Czechoslovakia — dissolved 1992 (Czechia and Slovakia are kept separately)",
    62: "Ethiopia PDR — dissolved 1993 (Ethiopia and Eritrea are kept separately)",
    186: "Serbia and Montenegro — dissolved 2006 (Serbia and Montenegro kept separately)",
    206: "Sudan (former) — partitioned 2011 (Sudan and South Sudan are kept separately)",
    228: "USSR — dissolved 1991 (its successor states are kept separately)",
    248: "Yugoslav SFR — dissolved 1992 (its successor states are kept separately)",
}

#: The single roll-up identity that exists in the real TCL snapshot: area 351 ("China") is
#: exactly the sum of its four reporting economies. Established by an exact search (MILP over
#: all 215 sub-5000 areas, so *proven* rather than sampled) against the 2026-07-15 snapshot:
#: it holds in all 64 years, and it is the only such relation in the whole area set — see
#: docs/AUDIT_FIXES.md (A1). `_verify_deny_list_invariant` re-checks it on every real build.
_CHINA_ROLLUP_CODE = 351
_CHINA_PART_CODES = (41, 96, 128, 214)

#: Relative tolerance for the roll-up identity. FAO's own arithmetic leaves ~4e-10 relative
#: deviation on it (measured), so an exact `==` would fire on float noise. 1e-6 is loose
#: enough to ignore that and far tighter than any real change of membership: dropping even
#: the smallest part (Macao) moves the sum by ~0.4%, four orders of magnitude above this.
_ROLLUP_REL_TOLERANCE = 1e-6

# Ordered candidate names for the total-agriculture aggregate item, most-preferred first.
# Matched case-insensitively. Confirmed against real TCL data in step 11: the live aggregate
# is "Crops and livestock products" (item code 1882) — the domain's own grand total. The
# other names are kept so the discovery still works on datasets that use the older labels.
_AGGREGATE_ITEM_EXACT = (
    "agricultural products, total",
    "total agricultural products",
    "crops and livestock products",
    "agriculture, total",
    "agricultural products total",
)
_AGGREGATE_ITEM_TOKENS = ("agricultur", "total")


class PanelReport(BaseModel):
    """Counts describing exactly what entered the panel and what was excluded, and why.

    Every raw observation of the selected item+element falls into exactly one bucket, and
    :meth:`check` asserts the buckets sum to the total (fail loud if they don't).
    """

    model_config = ConfigDict(frozen=True)

    item: str
    year_min: int
    year_max: int
    min_valid_years: int

    total_observations: int
    aggregate_areas_excluded: int
    aggregate_observations_excluded: int
    #: Nested/dissolved non-country areas below the 5000 cut (see _NON_COUNTRY_AREA_CODES).
    noncountry_areas_excluded: int
    noncountry_observations_excluded: int
    countries_considered: int
    countries_included: int
    countries_excluded_insufficient: int
    missing_value_observations: int
    nonpositive_value_observations: int
    valid_observations_in_panel: int
    valid_observations_excluded_by_gate: int

    #: country -> its valid-year count, for countries excluded by the completeness gate.
    excluded_country_valid_years: dict[str, int]

    def check(self) -> None:
        """Raise ReconciliationError unless every observation is accounted for."""
        accounted = (
            self.aggregate_observations_excluded
            + self.noncountry_observations_excluded
            + self.missing_value_observations
            + self.nonpositive_value_observations
            + self.valid_observations_in_panel
            + self.valid_observations_excluded_by_gate
        )
        if accounted != self.total_observations:
            raise ReconciliationError(
                f"panel reconciliation failed: {accounted} accounted != "
                f"{self.total_observations} total observations"
            )


@dataclass(frozen=True)
class Panel:
    """The validated per-country export-value panel plus its provenance/exclusion report.

    ``observations`` holds only the valid (value > 0) rows of countries that passed the
    completeness gate, tidy with columns ``area``, ``year`` (int), ``value`` (float),
    sorted by (area, year).
    """

    observations: pd.DataFrame
    report: PanelReport

    @property
    def countries(self) -> list[str]:
        """Countries in the panel, sorted."""
        return sorted(self.observations["area"].unique())

    def series(self, country: str) -> pd.Series:
        """Year-indexed export values for one country (ascending years)."""
        rows = self.observations[self.observations["area"] == country]
        return rows.set_index("year")["value"].sort_index()


def discover_aggregate_item(items: Iterable[str]) -> str:
    """Pick the total-agriculture aggregate item from the item names present.

    Prefers an exact match to a known aggregate label; otherwise accepts a single item
    containing both "agricultur" and "total". Raises :class:`AggregateItemNotFoundError`
    if none qualifies (the mandated halt — we never sum per-item rows instead).
    """
    by_lower = {name.lower(): name for name in items}
    for candidate in _AGGREGATE_ITEM_EXACT:
        if candidate in by_lower:
            return by_lower[candidate]
    token_matches = sorted(
        original
        for lower, original in by_lower.items()
        if all(tok in lower for tok in _AGGREGATE_ITEM_TOKENS)
    )
    if len(token_matches) == 1:
        return token_matches[0]
    raise AggregateItemNotFoundError(
        "no total-agriculture aggregate item found for Export Value; "
        f"candidates matching {_AGGREGATE_ITEM_TOKENS} were {token_matches!r}. "
        "Refusing to sum per-item rows (incompatible units) — a human must choose the item."
    )


def build_panel(
    frame: pd.DataFrame,
    settings: Settings,
    *,
    item_override: str | None = None,
    verify_deny_list: bool = False,
) -> Panel:
    """Construct the export-value panel from loaded TCL rows. See the module docstring.

    ``verify_deny_list`` opts into :func:`_verify_deny_list_invariant`, which asserts that
    FAOSTAT's area structure still matches what `_NON_COUNTRY_AREA_CODES` assumes. It is off
    by default and on for the real fetch path (``cli.cmd_run``): the synthetic fixtures carry
    a handful of invented areas, not FAOSTAT's real list, so holding them to the real
    snapshot's structure would assert nothing about FAOSTAT. See docs/DECISIONS.md.
    """
    export = frame[frame["element"] == TARGET_ELEMENT]
    if item_override is not None:
        item = item_override
    else:
        item = discover_aggregate_item(_unique(export["item"]))

    selected = export[export["item"] == item].copy()
    if verify_deny_list:
        # Before the year clip, deliberately: the invariant asks what the *snapshot* contains,
        # and the dissolved states stop reporting decades before it ends (USSR: 1991). Run on
        # the clipped frame, a legitimate CROPCAST_YEAR_MIN=2010 would look like a restructure.
        _verify_deny_list_invariant(selected)
    # Apply the optional panel-window clip (inclusive) before anything else, so every
    # downstream count — totals, aggregate split, validity, the completeness gate, and
    # the reconciliation — is computed on the clipped window. None means "whole snapshot".
    if settings.year_min is not None:
        selected = selected[selected["year"] >= settings.year_min]
    if settings.year_max is not None:
        selected = selected[selected["year"] <= settings.year_max]
    if selected.empty:
        # A window outside the snapshot selects nothing. Fail loud here, naming the window:
        # every count below would otherwise be computed on an empty frame, and the run would
        # die further down with an opaque pandas error instead of a diagnosable one.
        low = settings.year_min if settings.year_min is not None else "snapshot start"
        high = settings.year_max if settings.year_max is not None else "snapshot end"
        raise CompletenessError(
            f"no {TARGET_ELEMENT} observations of item {item!r} fall inside the requested "
            f"year window [{low}, {high}]; there is nothing to build a panel from"
        )
    if bool(selected.duplicated(["area", "year"]).any()):
        dup = selected[selected.duplicated(["area", "year"], keep=False)].iloc[0]
        raise SchemaValidationError(
            f"duplicate (area, year) for item {item!r}: {dup['area']!r} {int(dup['year'])}"
        )
    total_observations = len(selected)

    # Two-stage area filter: first the >= 5000 regional/economic-group aggregates, then the
    # nested/dissolved non-country areas that sit below that cut (China roll-up, dissolved
    # states, EU excl-intra-trade aggregates). Both are excluded *and counted* so the panel
    # is genuinely per-country and every observation still reconciles.
    countries, aggregate_obs, aggregate_areas = _split_off_aggregates(selected)
    countries, noncountry_obs, noncountry_areas = _split_off_non_countries(countries)

    value = countries["value"]
    missing_mask = value.isna()
    nonpositive_mask = (~missing_mask) & (value <= 0)
    valid_mask = (~missing_mask) & (value > 0)
    valid = countries[valid_mask]

    valid_years = _valid_year_counts(countries["area"], valid)
    included = sorted(c for c, n in valid_years.items() if n >= settings.min_valid_years)
    excluded = {c: n for c, n in sorted(valid_years.items()) if n < settings.min_valid_years}

    if not included:
        raise CompletenessError(
            f"no country has >= {settings.min_valid_years} valid Export Value years for "
            f"item {item!r}; {len(valid_years)} countries considered"
        )

    panel_obs = (
        valid[valid["area"].isin(included)][["area", "year", "value"]]
        .astype({"area": "object"})
        .sort_values(["area", "year"])
        .reset_index(drop=True)
    )

    report = PanelReport(
        item=item,
        year_min=int(countries["year"].min()),
        year_max=int(countries["year"].max()),
        min_valid_years=settings.min_valid_years,
        total_observations=total_observations,
        aggregate_areas_excluded=aggregate_areas,
        aggregate_observations_excluded=aggregate_obs,
        noncountry_areas_excluded=noncountry_areas,
        noncountry_observations_excluded=noncountry_obs,
        countries_considered=len(valid_years),
        countries_included=len(included),
        countries_excluded_insufficient=len(excluded),
        missing_value_observations=int(missing_mask.sum()),
        nonpositive_value_observations=int(nonpositive_mask.sum()),
        valid_observations_in_panel=len(panel_obs),
        valid_observations_excluded_by_gate=int(valid_mask.sum()) - len(panel_obs),
        excluded_country_valid_years=excluded,
    )
    report.check()  # fail loud if the observation counts don't reconcile
    return Panel(observations=panel_obs, report=report)


# --- helpers --------------------------------------------------------------------------


def _verify_deny_list_invariant(selected: pd.DataFrame) -> None:
    """Fail loud if FAOSTAT's area structure no longer matches what the deny-list assumes.

    `_NON_COUNTRY_AREA_CODES` is a fixed list of codes, proven complete against exactly one
    snapshot (2026-07-15, SHA `0598c7ac…`) and no other. FAOSTAT revises its area list, so the
    standing risk — disclosed in the README and flagged by both reviews — is that a re-fetch
    introduces a *newly nested* aggregate which then scores as a country. This guards the
    thing that would actually cause that (an area restructure), by asserting both:

    * (a) every denied code is still present. If one vanishes, the deny-list is filtering a
      code FAOSTAT no longer uses, and whatever replaced it is not being filtered.
    * (b) the one known roll-up identity, 351 == 41 + 96 + 128 + 214, still holds. If it
      stops, the roll-up's membership changed underneath the list.

    Deliberately **not** a general "does any area equal the sum of the others" guard. That
    question is subset-sum: the exact form (MILP over 215 areas) takes minutes per run, and a
    cheap approximation would *look* like a completeness guarantee without being one — which
    is the one thing this project must not ship. The targeted pair costs ~nothing, guards the
    real trigger, and promises only what it checks. See docs/DECISIONS.md (2026-07-17).

    Skips cleanly when there is no ``area_code`` column, or when the data carries none of the
    denied codes at all: the deny-list never applied to such data, so it cannot have been
    violated (same reasoning as :func:`_split_off_non_countries`). The residual is narrow and
    deliberate — a snapshot where *every* denied code vanished at once also skips. That would
    be a wholesale replacement of FAOSTAT's area coding, not the incremental drift this
    guards; claiming to catch it would be exactly the false promise described above.
    """
    if "area_code" not in selected.columns:
        return
    present = {code for code in selected["area_code"].map(_as_area_code) if code is not None}
    if not any(code in present for code in _NON_COUNTRY_AREA_CODES):
        return
    missing = sorted(code for code in _NON_COUNTRY_AREA_CODES if code not in present)
    if missing:
        named = "; ".join(f"{code} ({_NON_COUNTRY_AREA_CODES[code]})" for code in missing)
        raise DenyListInvariantError(
            f"deny-list presence check failed: Area Code(s) {missing} are no longer in the "
            f"FAOSTAT snapshot — {named}. The non-country deny-list was verified complete "
            "against the 2026-07-15 snapshot; a code leaving the area list means FAOSTAT "
            "restructured, so that verification no longer carries and a newly nested "
            "aggregate could be scoring as a country. Re-verify the deny-list against this "
            "snapshot (see docs/AUDIT_FIXES.md, A1) before trusting a per-country result."
        )
    _verify_china_rollup(selected)


def _verify_china_rollup(selected: pd.DataFrame) -> None:
    """Assert area 351 still equals the sum of its four parts, in every year 351 reports."""
    codes = selected["area_code"].map(_as_area_code)
    reported = selected[(codes == _CHINA_ROLLUP_CODE) & selected["value"].notna()]
    rollup = reported.groupby("year")["value"].sum()
    parts = selected[codes.isin(_CHINA_PART_CODES)].groupby("year")["value"].sum()
    # A part that stops reporting in a year 351 covers leaves its share out of the sum, so the
    # identity breaks and we fire — which is correct: that *is* a change of membership.
    aligned = parts.reindex(rollup.index, fill_value=0.0)

    deviation = (rollup - aligned).abs()
    breaks = deviation > rollup.abs() * _ROLLUP_REL_TOLERANCE
    if not bool(breaks.any()):
        return
    # First offending year, for a message that names one case.
    year = int(cast(int, breaks.idxmax()))
    raise DenyListInvariantError(
        f"deny-list roll-up identity check failed: Area Code {_CHINA_ROLLUP_CODE} no longer "
        f"equals the sum of {list(_CHINA_PART_CODES)} — in {year} it reports "
        f"{rollup.loc[year]:.6g} against a parts sum of {aligned.loc[year]:.6g} "
        f"({int(breaks.sum())} of {len(breaks)} reported years break the identity, relative "
        f"tolerance {_ROLLUP_REL_TOLERANCE:g}). This identity held in all 64 years of the "
        "2026-07-15 snapshot and was the sole roll-up in its whole area set, so a break means "
        "FAOSTAT restructured its areas. Re-verify the deny-list against this snapshot (see "
        "docs/AUDIT_FIXES.md, A1) before trusting a per-country result."
    )


def _unique(series: pd.Series) -> list[str]:
    # Categorical columns list *all* categories from .unique(); this returns only those
    # actually present, as plain strings.
    return [str(v) for v in pd.unique(series.astype("object"))]


def _split_off_aggregates(selected: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    """Return (country rows, #aggregate observations, #distinct aggregate areas)."""
    if "area_code" not in selected.columns:
        return selected, 0, 0
    is_aggregate = _bool_mask(selected["area_code"], _is_aggregate_area_code)
    aggregates = selected[is_aggregate]
    countries = selected[~is_aggregate]
    return countries, len(aggregates), int(aggregates["area"].astype("object").nunique())


def _as_area_code(code: object) -> int | None:
    """Parse a FAOSTAT Area Code to ``int``, or ``None`` if it is not one.

    The single place that decides what counts as an area code, so the two filters and the
    deny-list invariant cannot drift apart on e.g. a zero-padded ``"0351"``.
    """
    try:
        return int(str(code))
    except (TypeError, ValueError):
        return None


def _is_aggregate_area_code(code: object) -> bool:
    """True if the FAOSTAT area code denotes a regional/group aggregate (>= 5000)."""
    parsed = _as_area_code(code)
    return parsed is not None and parsed >= AGGREGATE_AREA_CODE_MIN


def _split_off_non_countries(selected: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    """Return (true-country rows, #non-country observations, #distinct non-country areas).

    Removes the sub-5000 nested/dissolved non-country areas (`_NON_COUNTRY_AREA_CODES`). If
    there is no Area Code column (e.g. a minimal fixture) nothing is removed and the counts
    are 0 — matching the aggregate filter's behaviour.
    """
    if "area_code" not in selected.columns:
        return selected, 0, 0
    is_non_country = _bool_mask(selected["area_code"], _is_non_country_area_code)
    non_countries = selected[is_non_country]
    countries = selected[~is_non_country]
    return countries, len(non_countries), int(non_countries["area"].astype("object").nunique())


def _bool_mask(codes: pd.Series, predicate: Callable[[object], bool]) -> pd.Series:
    """Map ``predicate`` over ``codes``, returning a genuinely boolean mask.

    The ``astype(bool)`` matters: ``Series.map`` over an *empty* column returns an empty
    Series of dtype ``object``, and ``frame[non_bool_series]`` is column selection, not row
    filtering — so an empty selection would come back as a frame with no columns at all and
    every later ``frame["area"]`` would raise a bare ``KeyError``.
    """
    return codes.map(predicate).astype(bool)


def _is_non_country_area_code(code: object) -> bool:
    """True if the area code is a sub-5000 roll-up/dissolved state (not an actual country).

    Parses to int first — exactly like :func:`_is_aggregate_area_code` — so a zero-padded or
    whitespace-padded code (``"0351"``) still matches. A raw string comparison would silently
    stop filtering if FAOSTAT ever changed the code formatting, which on this path would
    quietly re-contaminate the panel rather than fail loud.
    """
    return _as_area_code(code) in _NON_COUNTRY_AREA_CODES


def _valid_year_counts(all_areas: pd.Series, valid: pd.DataFrame) -> dict[str, int]:
    """Map every considered country to its number of valid years (0 if it has none)."""
    counts = valid.groupby("area", observed=True)["year"].nunique()
    return {str(area): int(counts.get(area, 0)) for area in pd.unique(all_areas.astype("object"))}
