"""Evaluation tests: RelMAE=1 for persistence, leakage tripwire, reconciliation, origins."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from cropcast import evaluate as evaluate_module
from cropcast.config import Settings
from cropcast.evaluate import (
    EvalReport,
    _ModelSpec,
    evaluate,
    rolling_origins,
    split_train_test,
)
from cropcast.exceptions import DegenerateEvaluationError, ReconciliationError
from cropcast.features import Covariates, build_pairs
from cropcast.panel import Panel, PanelReport


def make_panel(data: dict[str, dict[int, float]]) -> Panel:
    """Build a Panel with a correct window from {country: {year: value}}."""
    rows = [
        {"area": country, "year": year, "value": value}
        for country, series in data.items()
        for year, value in series.items()
    ]
    frame = pd.DataFrame(rows, columns=["area", "year", "value"]).sort_values(["area", "year"])
    frame = frame.reset_index(drop=True)
    total = len(frame)
    n = frame["area"].nunique()
    report = PanelReport(
        item="Agricultural Products, Total",
        year_min=int(frame["year"].min()),
        year_max=int(frame["year"].max()),
        min_valid_years=0,
        total_observations=total,
        aggregate_areas_excluded=0,
        aggregate_observations_excluded=0,
        noncountry_areas_excluded=0,
        noncountry_observations_excluded=0,
        countries_considered=n,
        countries_included=n,
        countries_excluded_insufficient=0,
        missing_value_observations=0,
        nonpositive_value_observations=0,
        valid_observations_in_panel=total,
        valid_observations_excluded_by_gate=0,
        excluded_country_valid_years={},
    )
    report.check()
    return Panel(observations=frame, report=report)


def _exponential(start: float, ratio: float, years: range) -> dict[int, float]:
    return {y: start * ratio ** (y - years.start) for y in years}


def _panel_two_growing() -> Panel:
    years = range(2000, 2021)
    return make_panel(
        {
            "Aa": _exponential(100.0, 1.10, years),
            "Bb": _exponential(200.0, 1.04, years),
        }
    )


# --- rolling origins ------------------------------------------------------------------


def test_rolling_origins_are_the_last_k() -> None:
    panel = _panel_two_growing()  # window 2000-2020
    settings = Settings()  # n_origins=5, min_origins=3
    assert rolling_origins(panel, 1, settings) == (2015, 2016, 2017, 2018, 2019)
    assert rolling_origins(panel, 3, settings) == (2013, 2014, 2015, 2016, 2017)


def test_too_few_origins_raises_degenerate() -> None:
    panel = make_panel({"Aa": _exponential(100.0, 1.1, range(2000, 2005))})  # window 2000-2004
    with pytest.raises(DegenerateEvaluationError, match="rolling origins available"):
        rolling_origins(panel, 3, Settings())


# --- leakage tripwire -----------------------------------------------------------------


def test_split_train_test_contract() -> None:
    """`split_train_test` filters as documented (train: target_year <= T; test: origin == T).

    NOTE: this only pins the helper's own contract — it asserts the predicate the function
    just applied, so it can never catch a leak introduced *elsewhere*. The engine-level
    tripwire below is the one that actually guards the training path.
    """
    panel = _panel_two_growing()
    pairs = build_pairs(panel, horizon=2, feature_set="AR")
    origin = 2015
    train, test = split_train_test(pairs.frame, origin)
    assert not train.empty and not test.empty
    assert (train["target_year"] <= origin).all()
    assert (test["origin"] == origin).all()
    # And the test pairs forecast the future (their target is strictly after the origin).
    assert (test["target_year"] > origin).all()


class _SpyForecaster:
    """A Forecaster that records every training target vector the real engine hands it."""

    name = "spy"

    def __init__(self, sink: list[np.ndarray]) -> None:
        self._sink = sink

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        self._sink.append(np.asarray(y, dtype=float))

    def predict_growth(self, x: np.ndarray) -> np.ndarray:
        return np.zeros(len(x), dtype=float)


def _panel_year_encoded() -> Panel:
    """A series whose 1-year log-growth in year t is exactly (t - 2000)/1000.

    Consequence: for horizon 1 the target g = lnX(t+1) - lnX(t) = (t+1-2000)/1000, so each
    training target *encodes its own target year* and can be decoded straight out of the raw
    `y` vector: target_year = round(g * 1000) + 2000. (Increments are kept tiny so the
    cumulative product cannot overflow.)
    """

    def encoded(start: float) -> dict[int, float]:
        values = {2000: start}
        for t in range(2001, 2021):
            values[t] = values[t - 1] * math.exp((t - 2000) / 1000)
        return values

    # Two countries so the pooled training path is exercised; both carry the same encoded
    # growths (only their level differs), so every training target decodes to a real year.
    return make_panel({"Encoded": encoded(1.0), "Encoded2": encoded(500.0)})


def test_leakage_tripwire_engine_never_trains_on_a_future_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """THE tripwire: spy on what the *real* evaluation engine actually feeds to fit().

    Unlike a property check on `split_train_test`, this decodes the target years out of the
    training vectors the engine really passed in, so it fails if leakage is introduced
    anywhere on the training path — including if the engine stops using the split helper at
    all. It also covers "scalers are fit on that origin's training pairs only": every fitted
    statistic lives inside the estimator that receives exactly this `y` (and its matching X).
    """
    panel = _panel_year_encoded()
    seen: list[np.ndarray] = []
    monkeypatch.setattr(
        evaluate_module,
        "_model_specs",
        lambda horizon, settings: [
            _ModelSpec("spy", needs_fit=True, factory=lambda: _SpyForecaster(seen))
        ],
    )
    result = evaluate(panel, Settings(horizons=(1,)), model_names=("spy",))
    origins = result.get("AR", 1, "spy").origins

    assert origins == (2015, 2016, 2017, 2018, 2019)
    assert len(seen) == len(origins)  # the engine fit once per origin, from scratch
    for origin, y in zip(origins, seen, strict=True):
        target_years = np.round(y * 1000).astype(int) + 2000
        assert target_years.size > 0
        assert int(target_years.max()) <= origin, (
            f"LEAK: at origin {origin} the engine trained on a pair whose target year is "
            f"{int(target_years.max())} — that value was not observable at the origin."
        )


# --- persistence-as-model gives RelMAE exactly 1 --------------------------------------


def test_persistence_model_scores_relmae_one() -> None:
    panel = _panel_two_growing()
    settings = Settings(horizons=(1,))
    result = evaluate(panel, settings, model_names=("persistence",))
    persistence = result.get("AR", 1, "persistence")
    assert persistence.n_countries == 2
    for score in persistence.country_scores:
        assert score.rel_mae == 1.0  # numerator and denominator are identical
    assert persistence.median_rel_mae == 1.0
    assert persistence.win_rate == 0.0  # 1.0 is not < 1.0
    persistence.report.check()


# --- drift is exact on a pure exponential series --------------------------------------


def test_drift_is_perfect_on_exponential_series() -> None:
    panel = _panel_two_growing()  # each series is exactly geometric
    settings = Settings(horizons=(3,))
    result = evaluate(panel, settings, model_names=("drift",))
    drift = result.get("AR", 3, "drift")
    # drift growth = h*mean(a1,a2,a3) = h*ln(ratio) = the true growth, so error is 0.
    assert drift.median_rel_mae == pytest.approx(0.0, abs=1e-9)
    assert drift.win_rate == 1.0
    assert drift.by_target_year  # per-target-year breakdown is populated


# --- constant series has no denominator and is excluded -------------------------------


def test_constant_series_is_excluded_and_counted() -> None:
    years = range(2000, 2021)
    panel = make_panel(
        {
            "Flat": {y: 100.0 for y in years},  # constant -> zero persistence error
            "Grow": _exponential(100.0, 1.05, years),
        }
    )
    settings = Settings(horizons=(1,))
    result = evaluate(panel, settings, model_names=("persistence",))
    persistence = result.get("AR", 1, "persistence")
    scored = {s.area for s in persistence.country_scores}
    assert scored == {"Grow"}  # Flat dropped
    assert persistence.report.excluded_by_reason.get("constant_series", 0) > 0
    persistence.report.check()


# --- reconciliation -------------------------------------------------------------------


def test_reconciliation_error_when_counts_do_not_balance() -> None:
    bad = EvalReport(
        feature_set="AR",
        horizon=1,
        model="ridge",
        origins=(2018, 2019),
        constructed=50,
        evaluated=10,  # 10 + 5 != 50
        excluded_by_reason={"constant_series": 5},
    )
    with pytest.raises(ReconciliationError, match="evaluation reconciliation failed"):
        bad.check()


def test_evaluation_reconciles_across_all_pairs() -> None:
    panel = _panel_two_growing()
    settings = Settings(horizons=(1, 2))
    result = evaluate(panel, settings, model_names=("persistence", "drift", "ridge"))
    assert len(result.results) == 2 * 1 * 3  # horizons x feature_sets(AR only) x models
    for model_result in result.results:
        model_result.report.check()  # every reconciliation balances
        constructed = model_result.report.constructed
        evaluated = model_result.report.evaluated
        excluded = sum(model_result.report.excluded_by_reason.values())
        assert evaluated + excluded == constructed


# --- full integration with covariates (AR + FULL) -------------------------------------


def test_get_missing_result_raises_keyerror() -> None:
    result = evaluate(_panel_two_growing(), Settings(horizons=(1,)), model_names=("persistence",))
    with pytest.raises(KeyError):
        result.get("FULL", 1, "mlp")  # never evaluated


def test_full_evaluation_with_covariates_covers_both_feature_sets() -> None:
    years = range(2000, 2021)
    panel = make_panel(
        {
            "Aa": _exponential(100.0, 1.08, years),
            "Bb": _exponential(200.0, 1.05, years),
            "Cc": _exponential(50.0, 1.11, years),
        }
    )
    covariates = Covariates(
        production={c: _exponential(100.0, 1.02, years) for c in ("Aa", "Bb", "Cc")},
        pesticide={c: _exponential(10.0, 1.03, years) for c in ("Aa", "Bb", "Cc")},
    )
    settings = Settings(horizons=(3,))
    result = evaluate(
        panel, settings, covariates=covariates, model_names=("persistence", "drift", "ridge")
    )
    feature_sets = {r.feature_set for r in result.results}
    assert feature_sets == {"AR", "FULL"}
    # Headline shape: FULL, h=3, a learned model vs persistence.
    ridge_full = result.get("FULL", 3, "ridge")
    assert ridge_full.n_countries == 3
    assert np.isfinite(ridge_full.median_rel_mae)
