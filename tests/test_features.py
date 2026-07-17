"""Feature tests: exact log-growths (to 1e-12) and hand-counted exclusion reasons."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

import synthetic
from cropcast.exceptions import ReconciliationError, SchemaValidationError
from cropcast.features import (
    AR_FEATURES,
    FULL_FEATURES,
    Covariates,
    CovariateSpec,
    PairReport,
    build_covariates,
    build_pairs,
)
from cropcast.load import load_domain
from cropcast.panel import Panel, PanelReport

LN2 = math.log(2.0)
LN3 = math.log(3.0)
LN15 = math.log(1.5)


def _dummy_report() -> PanelReport:
    # build_pairs never reads the panel report; this is just a well-formed placeholder.
    return PanelReport(
        item="X",
        year_min=0,
        year_max=0,
        min_valid_years=0,
        total_observations=0,
        aggregate_areas_excluded=0,
        aggregate_observations_excluded=0,
        noncountry_areas_excluded=0,
        noncountry_observations_excluded=0,
        countries_considered=0,
        countries_included=0,
        countries_excluded_insufficient=0,
        missing_value_observations=0,
        nonpositive_value_observations=0,
        valid_observations_in_panel=0,
        valid_observations_excluded_by_gate=0,
        excluded_country_valid_years={},
    )


def make_panel(data: dict[str, dict[int, float]]) -> Panel:
    """Build a Panel straight from {country: {year: value}} (bypassing the gate)."""
    import pandas as pd

    rows = [
        {"area": country, "year": year, "value": value}
        for country, series in data.items()
        for year, value in series.items()
    ]
    frame = pd.DataFrame(rows, columns=["area", "year", "value"])
    frame = frame.sort_values(["area", "year"]).reset_index(drop=True)
    return Panel(observations=frame, report=_dummy_report())


def _geometric(start_value: float, ratio: float, years: range) -> dict[int, float]:
    first = years.start
    return {y: start_value * ratio ** (y - first) for y in years}


# --- exact log-growths ----------------------------------------------------------------


def test_ar_log_growths_are_exact() -> None:
    years = range(2000, 2016)
    panel = make_panel({"Zeta": _geometric(100.0, 2.0, years)})  # X grows x2 each year
    pairs = build_pairs(panel, horizon=3, feature_set="AR")

    assert pairs.feature_names == AR_FEATURES
    assert pairs.report.constructed == 10  # origins 2003..2012
    assert pairs.report.valid == 10
    x, y = pairs.matrix()
    assert x.shape == (10, 3)
    # a1 = a2 = a3 = ln 2 exactly; target at h=3 is 3 ln 2.
    assert np.allclose(x, LN2, atol=1e-12)
    assert np.allclose(y, 3 * LN2, atol=1e-12)


def test_full_log_growths_are_exact() -> None:
    years = range(2000, 2016)
    panel = make_panel({"Zeta": _geometric(100.0, 2.0, years)})
    covariates = Covariates(
        production={"Zeta": _geometric(50.0, 3.0, years)},  # p-growths = ln 3
        pesticide={"Zeta": _geometric(10.0, 1.5, years)},  # q-growths = ln 1.5
    )
    pairs = build_pairs(panel, horizon=3, feature_set="FULL", covariates=covariates)

    assert pairs.feature_names == FULL_FEATURES
    frame = pairs.frame
    assert np.allclose(frame[["a1", "a2", "a3"]].to_numpy(), LN2, atol=1e-12)
    assert np.allclose(frame[["p1", "p2", "p3"]].to_numpy(), LN3, atol=1e-12)
    assert np.allclose(frame[["q1", "q2", "q3"]].to_numpy(), LN15, atol=1e-12)
    assert np.allclose(frame["target"].to_numpy(), 3 * LN2, atol=1e-12)
    # base / target_value are levels, used later to back-transform predictions.
    row = frame[frame["origin"] == 2003].iloc[0]
    assert row["base"] == pytest.approx(100.0 * 2**3)
    assert row["target_value"] == pytest.approx(100.0 * 2**6)
    assert row["target_year"] == 2006


# --- exclusion reasons (hand-counted) -------------------------------------------------


def test_ar_exclusion_reasons_are_counted() -> None:
    # Export years present except 2004 is missing. h = 1, origins 2003..2008.
    present = [2000, 2001, 2002, 2003, 2005, 2006, 2007, 2008, 2009]
    panel = make_panel({"R": {y: 100.0 for y in present}})
    pairs = build_pairs(panel, horizon=1, feature_set="AR")

    r = pairs.report
    assert r.constructed == 6
    assert r.valid == 1  # only t=2008 has 2005..2009 all present
    assert r.excluded_by_reason == {
        "missing_target": 1,  # t=2003 -> target 2004
        "missing_base": 1,  # t=2004 -> base 2004 absent
        "missing_ar_lag": 3,  # t=2005,2006,2007 -> a lag hits 2004
    }
    r.check()  # reconciles


def test_full_covariate_reasons_are_counted() -> None:
    years = range(2000, 2011)
    panel = make_panel({"S": {y: 100.0 for y in years}})  # exports all present
    production = {"S": {y: 50.0 for y in years}}  # all present, positive
    pesticide_values = {y: 10.0 for y in years if y != 2005}  # 2005 missing
    pesticide_values[2007] = 0.0  # present but nonpositive
    covariates = Covariates(production=production, pesticide={"S": pesticide_values})

    pairs = build_pairs(panel, horizon=1, feature_set="FULL", covariates=covariates)
    r = pairs.report
    assert r.constructed == 7  # origins 2003..2009
    assert r.valid == 2  # t=2003, 2004
    assert r.excluded_by_reason == {
        "missing_covariate": 4,  # t=2005,2006,2007,2008 need pesticide 2005
        "nonpositive_covariate": 1,  # t=2009 needs pesticide 2007 == 0
    }
    r.check()


def test_full_without_covariates_raises() -> None:
    panel = make_panel({"Z": {y: 100.0 for y in range(2000, 2016)}})
    with pytest.raises(ValueError, match="FULL feature set requires covariates"):
        build_pairs(panel, horizon=3, feature_set="FULL")


def test_unknown_feature_set_raises() -> None:
    panel = make_panel({"Z": {y: 100.0 for y in range(2000, 2016)}})
    with pytest.raises(ValueError, match="unknown feature_set"):
        build_pairs(panel, horizon=3, feature_set="NOPE")


def test_short_country_yields_no_pairs() -> None:
    panel = make_panel({"Tiny": {2000: 100.0, 2001: 110.0, 2002: 120.0}})  # <4 years
    pairs = build_pairs(panel, horizon=1, feature_set="AR")
    assert pairs.report.constructed == 0
    assert pairs.frame.empty
    x, y = pairs.matrix()
    assert x.shape == (0, 3)
    assert y.shape == (0,)


def test_pair_report_reconciliation_error() -> None:
    bad = PairReport(
        feature_set="AR",
        horizon=1,
        constructed=10,
        valid=3,
        excluded_by_reason={"missing_target": 2},  # 3 + 2 != 10
    )
    with pytest.raises(ReconciliationError, match="pair reconciliation failed"):
        bad.check()


# --- covariate extraction from frames -------------------------------------------------


def _covariate_zip(tmp_path: Path, name: str, rows: list[dict[str, str]]) -> Path:
    return synthetic.write_zip(tmp_path / name, rows)


def test_build_covariates_from_frames(tmp_path: Path) -> None:
    qi_rows = [
        synthetic.obs(
            "Zeta",
            "Agriculture",
            "Gross Production Index Number (2014-2016 = 100)",
            year,
            100.0 + year - 2000,
            unit="index",
        )
        for year in range(2000, 2005)
    ]
    rp_rows = [
        synthetic.obs("Zeta", "Pesticides (total)", "Agricultural Use", year, 5.0, unit="t")
        for year in range(2000, 2005)
    ]
    qi = load_domain(_covariate_zip(tmp_path, "qi.zip", qi_rows), "QI")
    rp = load_domain(_covariate_zip(tmp_path, "rp.zip", rp_rows), "RP")

    covariates = build_covariates(qi, rp)
    # Element matched by substring despite the "(2014-2016 = 100)" suffix.
    assert covariates.production["Zeta"][2003] == pytest.approx(103.0)
    assert covariates.pesticide["Zeta"][2004] == pytest.approx(5.0)


def test_build_covariates_missing_selection_raises(tmp_path: Path) -> None:
    qi_rows = [synthetic.obs("Zeta", "Crops", "Some Other Element", 2000, 1.0)]
    rp_rows = [synthetic.obs("Zeta", "Pesticides (total)", "Agricultural Use", 2000, 5.0)]
    qi = load_domain(_covariate_zip(tmp_path, "qi.zip", qi_rows), "QI")
    rp = load_domain(_covariate_zip(tmp_path, "rp.zip", rp_rows), "RP")
    with pytest.raises(SchemaValidationError, match="no rows for covariate QI"):
        build_covariates(qi, rp)


def test_build_covariates_duplicate_raises(tmp_path: Path) -> None:
    spec = CovariateSpec("QI", element="Idx", item="Agriculture")
    rows = [
        synthetic.obs("Zeta", "Agriculture", "Idx", 2000, 1.0),
        synthetic.obs("Zeta", "Agriculture", "Idx", 2000, 2.0),
    ]
    qi = load_domain(_covariate_zip(tmp_path, "qi.zip", rows), "QI")
    rp = load_domain(_covariate_zip(tmp_path, "rp.zip", rows), "RP")
    with pytest.raises(SchemaValidationError, match="duplicate"):
        build_covariates(qi, rp, production=spec, pesticide=spec)


def test_covariate_nan_values_are_dropped(tmp_path: Path) -> None:
    spec = CovariateSpec("QI", element="Idx", item="Agriculture")
    rows = [
        synthetic.obs("Zeta", "Agriculture", "Idx", 2000, 1.0),
        synthetic.obs("Zeta", "Agriculture", "Idx", 2001, None),  # blank -> dropped
    ]
    qi = load_domain(_covariate_zip(tmp_path, "qi.zip", rows), "QI")
    covariates = build_covariates(qi, qi, production=spec, pesticide=spec)
    assert 2000 in covariates.production["Zeta"]
    assert 2001 not in covariates.production["Zeta"]
