"""Golden tests for the panel: hand-computed completeness gate and exclusion counts.

The fixture below is small enough to add up by hand. Selected item+element observations:

    Alpha  (code 1)   : 2000-2015, 16 positive values                -> 16 valid  (INCLUDED)
    Beta   (code 2)   : 2000-2014, 15 rows; 2005 = 0, 2006 = blank   -> 13 valid  (INCLUDED)
    Gamma  (code 3)   : 2000-2010, 11 positive values                -> 11 valid  (excluded: <12)
    World  (code 5000): 2000-2015, 16 values                         -> aggregate (excluded)

Plus decoy rows (Alpha Import value; Alpha Wheat Export value) that must be filtered out.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import synthetic
from cropcast.config import Settings
from cropcast.exceptions import (
    AggregateItemNotFoundError,
    CompletenessError,
    ReconciliationError,
    SchemaValidationError,
)
from cropcast.load import load_domain
from cropcast.panel import (
    Panel,
    PanelReport,
    _is_aggregate_area_code,
    _is_non_country_area_code,
    _split_off_aggregates,
    _split_off_non_countries,
    build_panel,
    discover_aggregate_item,
)

AGG = "Agricultural Products, Total"


def _rows_for(
    area: str,
    area_code: str,
    series: list[tuple[int, float | None]],
    *,
    item: str = AGG,
    element: str = "Export value",
) -> list[dict[str, str]]:
    return [
        synthetic.obs(area, item, element, year, value, area_code=area_code)
        for year, value in series
    ]


def _golden_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    rows += _rows_for("Alpha", "1", [(y, 100.0) for y in range(2000, 2016)])  # 16 valid
    beta = [(y, 100.0) for y in range(2000, 2015)]  # 2000..2014
    beta[5] = (2005, 0.0)  # nonpositive
    beta[6] = (2006, None)  # missing
    rows += _rows_for("Beta", "2", beta)  # 13 valid
    rows += _rows_for("Gamma", "3", [(y, 100.0) for y in range(2000, 2011)])  # 11 valid
    rows += _rows_for("World", "5000", [(y, 1000.0) for y in range(2000, 2016)])  # aggregate
    # Decoys that must be filtered out (wrong element / wrong item):
    rows += _rows_for("Alpha", "1", [(2000, 50.0)], element="Import value")
    rows += _rows_for("Alpha", "1", [(2000, 10.0)], item="Wheat")
    return rows


def _golden_panel(tmp_path: Path) -> Panel:
    zip_path = synthetic.write_zip(tmp_path / "tcl.zip", _golden_rows())
    frame = load_domain(zip_path, "TCL")
    return build_panel(frame, Settings())


def test_completeness_gate_and_counts_match_hand_computed(tmp_path: Path) -> None:
    panel = _golden_panel(tmp_path)
    r = panel.report

    assert r.item == AGG
    assert (r.year_min, r.year_max) == (2000, 2015)
    assert r.total_observations == 58  # 16 + 15 + 11 + 16
    assert r.aggregate_areas_excluded == 1
    assert r.aggregate_observations_excluded == 16
    assert r.countries_considered == 3
    assert r.countries_included == 2
    assert r.countries_excluded_insufficient == 1
    assert r.missing_value_observations == 1
    assert r.nonpositive_value_observations == 1
    assert r.valid_observations_in_panel == 29  # Alpha 16 + Beta 13
    assert r.valid_observations_excluded_by_gate == 11  # Gamma
    assert r.excluded_country_valid_years == {"Gamma": 11}


def test_panel_observations_are_valid_and_included_only(tmp_path: Path) -> None:
    panel = _golden_panel(tmp_path)
    assert panel.countries == ["Alpha", "Beta"]
    assert len(panel.observations) == 29
    assert (panel.observations["value"] > 0).all()
    # Beta's zero (2005) and blank (2006) years are absent.
    beta = panel.series("Beta")
    assert 2005 not in beta.index
    assert 2006 not in beta.index
    assert beta.loc[2004] == pytest.approx(100.0)


def test_reconciliation_holds(tmp_path: Path) -> None:
    panel = _golden_panel(tmp_path)
    panel.report.check()  # must not raise


# --- nested roll-ups and dissolved states (logic review, 2026-07-17) ------------------
#
# The >= 5000 rule alone is not enough to make the panel per-country: FAOSTAT nests the
# "China" roll-up (351) above its four reporting economies, and keeps dissolved states
# (USSR, ...) as ordinary sub-5000 areas. Verified against the real 2026-07-15 TCL
# snapshot: area 351's value equals mainland + Taiwan + Hong Kong + Macao in all 64 years,
# so keeping it double-counts those economies in the pooled model and the per-country
# metrics. This fixture mirrors that exact shape.


def _nested_rows() -> list[dict[str, str]]:
    years = range(2000, 2016)  # 16 years, comfortably over the 12-year gate
    rows: list[dict[str, str]] = []
    rows += _rows_for("Realland", "1", [(y, 100.0) for y in years])
    # The four China reporting economies — genuine, and must be KEPT.
    rows += _rows_for("China, mainland", "41", [(y, 40.0) for y in years])
    rows += _rows_for("China, Taiwan Province of", "214", [(y, 30.0) for y in years])
    rows += _rows_for("China, Hong Kong SAR", "96", [(y, 20.0) for y in years])
    rows += _rows_for("China, Macao SAR", "128", [(y, 10.0) for y in years])
    # The roll-up: exactly the sum of the four above, as in the real snapshot. Must be DROPPED.
    rows += _rows_for("China", "351", [(y, 100.0) for y in years])
    # A dissolved state that no longer exists. Must be DROPPED.
    rows += _rows_for("USSR", "228", [(y, 500.0) for y in years])
    return rows


def test_nested_rollup_and_dissolved_areas_are_excluded_and_counted(tmp_path: Path) -> None:
    """The China roll-up and dissolved states must not reach a 'per-country' panel."""
    zip_path = synthetic.write_zip(tmp_path / "tcl.zip", _nested_rows())
    panel = build_panel(load_domain(zip_path, "TCL"), Settings())
    r = panel.report

    # The roll-up and the dissolved state are gone; the four real economies remain.
    assert "China" not in panel.countries  # the 351 roll-up (double-counts its parts)
    assert "USSR" not in panel.countries
    assert panel.countries == [
        "China, Hong Kong SAR",
        "China, Macao SAR",
        "China, Taiwan Province of",
        "China, mainland",
        "Realland",
    ]
    # Excluded *and counted* — never silently dropped.
    assert r.noncountry_areas_excluded == 2  # China (351), USSR (228)
    assert r.noncountry_observations_excluded == 32  # 2 areas x 16 years
    assert r.countries_considered == 5
    assert r.countries_included == 5
    r.check()  # every observation still reconciles


def test_noncountry_filter_survives_zero_padded_area_codes(tmp_path: Path) -> None:
    """A padded code must still match: the filter parses to int, it does not string-compare.

    A raw string comparison would silently stop excluding the roll-up if FAOSTAT changed the
    code formatting — re-contaminating the panel without failing loud.
    """
    years = range(2000, 2016)
    rows = _rows_for("Realland", "1", [(y, 100.0) for y in years])
    rows += _rows_for("China", "0351", [(y, 100.0) for y in years])  # zero-padded
    zip_path = synthetic.write_zip(tmp_path / "t.zip", rows)
    panel = build_panel(load_domain(zip_path, "TCL"), Settings())
    assert "China" not in panel.countries
    assert panel.report.noncountry_areas_excluded == 1


def test_reconciliation_error_when_counts_do_not_balance() -> None:
    bad = PanelReport(
        item=AGG,
        year_min=2000,
        year_max=2010,
        min_valid_years=12,
        total_observations=100,
        aggregate_areas_excluded=0,
        aggregate_observations_excluded=0,
        noncountry_areas_excluded=0,
        noncountry_observations_excluded=0,
        countries_considered=1,
        countries_included=1,
        countries_excluded_insufficient=0,
        missing_value_observations=0,
        nonpositive_value_observations=0,
        valid_observations_in_panel=1,  # 0+0+0+1+0 = 1 != 100
        valid_observations_excluded_by_gate=0,
        excluded_country_valid_years={},
    )
    with pytest.raises(ReconciliationError, match="reconciliation failed"):
        bad.check()


def test_no_country_passes_gate_raises_completeness(tmp_path: Path) -> None:
    rows = _rows_for("Gamma", "3", [(y, 100.0) for y in range(2000, 2011)])  # 11 valid < 12
    frame = load_domain(synthetic.write_zip(tmp_path / "tcl.zip", rows), "TCL")
    with pytest.raises(CompletenessError, match="no country has >= 12"):
        build_panel(frame, Settings())


def test_missing_area_code_skips_aggregate_filter(tmp_path: Path) -> None:
    # A minimal frame without an Area Code column: no area filtering, count is 0.
    rows = _rows_for("Alpha", "1", [(y, 100.0) for y in range(2000, 2016)])
    minimal = ["Area", "Item", "Element", "Year", "Unit", "Value"]
    frame = load_domain(synthetic.write_zip(tmp_path / "tcl.zip", rows, columns=minimal), "TCL")
    panel = build_panel(frame, Settings())
    assert panel.report.aggregate_areas_excluded == 0
    assert panel.countries == ["Alpha"]


def test_duplicate_area_year_raises(tmp_path: Path) -> None:
    rows = _rows_for("Alpha", "1", [(2000, 100.0), (2000, 101.0)])
    frame = load_domain(synthetic.write_zip(tmp_path / "tcl.zip", rows), "TCL")
    with pytest.raises(SchemaValidationError, match="duplicate"):
        build_panel(frame, Settings())


def test_item_override_bypasses_discovery(tmp_path: Path) -> None:
    rows = _rows_for("Alpha", "1", [(y, 100.0) for y in range(2000, 2016)], item="Custom Total")
    frame = load_domain(synthetic.write_zip(tmp_path / "tcl.zip", rows), "TCL")
    panel = build_panel(frame, Settings(), item_override="Custom Total")
    assert panel.report.item == "Custom Total"
    assert panel.report.countries_included == 1


def test_year_window_clip_restricts_the_panel(tmp_path: Path) -> None:
    # Alpha spans 2000-2015 (16 valid years). Clipping the window to [2004, 2011]
    # (inclusive) must restrict the panel to those 8 years — every downstream count
    # and the window itself reflect the clip. Regression: the settings.year_min/
    # year_max fields used to be validated and env-parsed but never applied.
    rows = _rows_for("Alpha", "1", [(y, 100.0) for y in range(2000, 2016)])
    frame = load_domain(synthetic.write_zip(tmp_path / "tcl.zip", rows), "TCL")
    panel = build_panel(frame, Settings(min_valid_years=4, year_min=2004, year_max=2011))
    assert (panel.report.year_min, panel.report.year_max) == (2004, 2011)
    assert panel.report.total_observations == 8  # 2004..2011 inclusive
    assert panel.report.valid_observations_in_panel == 8
    assert list(panel.series("Alpha").index) == list(range(2004, 2012))
    panel.report.check()  # counts still reconcile on the clipped window


def test_year_window_open_ended_clip(tmp_path: Path) -> None:
    # Only a lower bound: keep 2010 onward, drop everything before it.
    rows = _rows_for("Alpha", "1", [(y, 100.0) for y in range(2000, 2016)])
    frame = load_domain(synthetic.write_zip(tmp_path / "tcl.zip", rows), "TCL")
    panel = build_panel(frame, Settings(min_valid_years=4, year_min=2010))
    assert (panel.report.year_min, panel.report.year_max) == (2010, 2015)
    assert panel.report.total_observations == 6  # 2010..2015 inclusive


@pytest.mark.parametrize(
    ("kwargs", "label"),
    [
        ({"year_min": 3000}, "year_min past the end of the data"),
        ({"year_max": 1900}, "year_max before the start of the data"),
        ({"year_min": 2025, "year_max": 2030}, "window entirely outside the snapshot"),
    ],
)
def test_year_window_that_selects_nothing_fails_loud(
    tmp_path: Path, kwargs: dict[str, int], label: str
) -> None:
    """A clip that selects no rows must raise CompletenessError, not an opaque KeyError.

    `year_min`/`year_max` are user-facing (``CROPCAST_YEAR_MIN`` / ``CROPCAST_YEAR_MAX``), so a
    window outside the snapshot is reachable by a plain typo. The documented contract is the
    ordinary fail-loud path — "no country meets the gate" — and the error must name the window
    so the cause is obvious. Regression: applying the clip made the empty frame reachable, and
    the area split then raised `KeyError: 'area'` from inside pandas instead.
    """
    rows = _rows_for("Alpha", "1", [(y, 100.0) for y in range(2000, 2016)])
    frame = load_domain(synthetic.write_zip(tmp_path / "tcl.zip", rows), "TCL")
    with pytest.raises(CompletenessError, match="year window"):
        build_panel(frame, Settings(min_valid_years=4, **kwargs))


def test_empty_area_split_keeps_its_columns(tmp_path: Path) -> None:
    """The area splits must stay column-preserving on an empty frame.

    `.map()` over an empty column yields a non-boolean empty Series, and `frame[series]` then
    means *column selection*, silently returning a frame with no columns at all. Both splits
    coerce to bool so an empty selection stays an empty frame with its schema intact.
    """
    rows = _rows_for("Alpha", "1", [(y, 100.0) for y in range(2000, 2016)])
    frame = load_domain(synthetic.write_zip(tmp_path / "tcl.zip", rows), "TCL")
    empty = frame.iloc[:0]
    for split in (_split_off_aggregates, _split_off_non_countries):
        kept, n_obs, n_areas = split(empty)
        assert (n_obs, n_areas) == (0, 0)
        assert "area" in kept.columns  # not silently reduced to a zero-column frame
        assert len(kept) == 0


# --- discover_aggregate_item ----------------------------------------------------------


def test_discover_prefers_exact_known_label() -> None:
    assert discover_aggregate_item(["Wheat", AGG, "Maize"]) == AGG


def test_discover_accepts_single_token_match() -> None:
    items = ["Wheat", "Total Agriculture Trade"]
    assert discover_aggregate_item(items) == "Total Agriculture Trade"


def test_discover_raises_when_none_match() -> None:
    with pytest.raises(AggregateItemNotFoundError):
        discover_aggregate_item(["Wheat", "Maize", "Barley"])


def test_discover_raises_when_ambiguous() -> None:
    with pytest.raises(AggregateItemNotFoundError):
        discover_aggregate_item(["Total Agricultural Exports", "Total Agriculture Imports"])


def test_series_returns_year_indexed_values(tmp_path: Path) -> None:
    panel = _golden_panel(tmp_path)
    alpha = panel.series("Alpha")
    assert isinstance(alpha, pd.Series)
    assert list(alpha.index) == list(range(2000, 2016))  # sorted by year
    assert (alpha == 100.0).all()  # values written as exactly 100


def test_is_aggregate_area_code_guard() -> None:
    assert _is_aggregate_area_code("5000") is True
    assert _is_aggregate_area_code("4999") is False
    assert _is_aggregate_area_code("1") is False
    # Non-numeric or missing codes are treated as "not an aggregate" (kept as a country).
    assert _is_aggregate_area_code("not-a-number") is False
    assert _is_aggregate_area_code(None) is False


def test_is_non_country_area_code_guard() -> None:
    assert _is_non_country_area_code("351") is True  # the China roll-up
    assert _is_non_country_area_code("0351") is True  # parsed as an int, so padding is fine
    assert _is_non_country_area_code(" 228 ") is True  # USSR, whitespace-padded
    assert _is_non_country_area_code("41") is False  # China, mainland — a real economy, kept
    assert _is_non_country_area_code("1") is False
    # Non-numeric or missing codes are treated as "not a known non-country" (kept), matching
    # _is_aggregate_area_code's behaviour rather than guessing.
    assert _is_non_country_area_code("not-a-number") is False
    assert _is_non_country_area_code(None) is False
