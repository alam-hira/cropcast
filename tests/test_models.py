"""Model tests: baselines reproduce hand-computed forecasts; all satisfy the protocol."""

from __future__ import annotations

import math

import numpy as np
import pytest

from cropcast.models import (
    Drift,
    Forecaster,
    Persistence,
    baselines,
    gradient_boosting,
    growth_to_level,
    learned_models,
    mlp,
    predict_level,
    ridge,
)


def _all_forecasters() -> list[Forecaster]:
    return [Persistence(), Drift(3), ridge(), gradient_boosting(), mlp()]


def test_every_forecaster_satisfies_the_protocol() -> None:
    for forecaster in _all_forecasters():
        assert isinstance(forecaster, Forecaster)
        assert isinstance(forecaster.name, str) and forecaster.name


def test_factories_return_expected_names() -> None:
    assert [f.name for f in baselines(3)] == ["persistence", "drift"]
    assert [f.name for f in learned_models()] == ["ridge", "gradient_boosting", "mlp"]


def test_persistence_predicts_zero_growth() -> None:
    x = np.array([[0.1, -0.2, 0.3], [0.0, 0.0, 0.0]])
    model = Persistence()
    model.fit(x, np.array([1.0, 2.0]))  # fit is a no-op
    growth = model.predict_growth(x)
    assert np.array_equal(growth, np.zeros(2))
    # Converted back to level space, persistence just repeats the base value.
    base = np.array([100.0, 250.0])
    assert np.allclose(predict_level(model, x, base), base)


def test_baseline_fit_is_a_noop() -> None:
    assert Persistence().fit(np.zeros((2, 3)), np.zeros(2)) is None
    assert Drift(1).fit(np.zeros((2, 3)), np.zeros(2)) is None


def test_drift_is_horizon_times_mean_of_first_three() -> None:
    # Only the first three columns (a1, a2, a3) matter, even with FULL-width features.
    x = np.array([[0.1, 0.2, 0.3, 9.0, 9.0, 9.0], [0.0, 0.0, 0.6, -1.0, -1.0, -1.0]])
    model = Drift(horizon=2)
    growth = model.predict_growth(x)
    assert growth == pytest.approx([2 * 0.2, 2 * 0.2])  # mean of each row's first three = 0.2


def test_growth_to_level_matches_formula() -> None:
    base = np.array([100.0, 200.0, 50.0])
    growth = np.array([math.log(2.0), 0.0, -math.log(2.0)])
    assert growth_to_level(base, growth) == pytest.approx([200.0, 200.0, 25.0])


def test_learned_models_fit_and_predict_finite_shapes() -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(size=(80, 3))
    y = 0.5 * x[:, 0] - 0.3 * x[:, 1] + 0.02 * rng.normal(size=80)
    for model in learned_models():
        model.fit(x, y)
        pred = model.predict_growth(x)
        assert pred.shape == (80,)
        assert np.all(np.isfinite(pred))


def test_ridge_learns_a_linear_signal() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(size=(200, 3))
    y = 0.7 * x[:, 0] - 0.4 * x[:, 2] + 0.01 * rng.normal(size=200)
    model = ridge()
    model.fit(x, y)
    pred = model.predict_growth(x)
    # On a near-linear signal Ridge should track the target closely.
    assert np.corrcoef(pred, y)[0, 1] > 0.95
