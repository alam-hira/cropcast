"""Forecasters: two naive baselines and three pooled scikit-learn models.

Everything predicts in **log-growth space** (the target ``g``) behind one interface, so the
evaluation engine can treat them interchangeably::

    class Forecaster(Protocol):
        name: str
        def fit(self, x, y) -> None: ...
        def predict_growth(self, x) -> np.ndarray: ...

Predictions are turned back into dollars with :func:`growth_to_level`
(``X̂ = X(t) · exp(ĝ)``). The baselines are computed per country from that country's own
history and ignore ``fit``; the ML models are pooled across all countries and fit per
rolling origin (build plan §4.3–4.4). Hyperparameters are fixed and documented — no tuning.

The first three feature columns are always ``a1, a2, a3`` (the export log-growth lags) in
both the AR and FULL feature sets, which is what the drift baseline relies on.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

# The number of leading feature columns that are the export log-growth lags a1, a2, a3.
_AR_GROWTH_COLUMNS = 3


@runtime_checkable
class Forecaster(Protocol):
    """A model that learns (or ignores) training pairs and predicts growth-space targets."""

    name: str

    def fit(self, x: np.ndarray, y: np.ndarray) -> None: ...

    def predict_growth(self, x: np.ndarray) -> np.ndarray: ...


class Persistence:
    """Naive baseline: forecast no change. ĝ = 0, i.e. X̂(t+h) = X(t)."""

    name = "persistence"

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        return None

    def predict_growth(self, x: np.ndarray) -> np.ndarray:
        return np.zeros(len(x), dtype=float)


class Drift:
    """'Recent trend continues': ĝ = h × mean(a1, a2, a3).

    The average of the country's last three observed 1-year export log-growths, extended
    ``horizon`` years. Uses only the first three feature columns, so it behaves identically
    for the AR and FULL feature sets.
    """

    name = "drift"

    def __init__(self, horizon: int) -> None:
        self.horizon = horizon

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        return None

    def predict_growth(self, x: np.ndarray) -> np.ndarray:
        recent = np.asarray(x, dtype=float)[:, :_AR_GROWTH_COLUMNS]
        return self.horizon * recent.mean(axis=1)


class _SklearnForecaster:
    """Adapter wrapping any fitted-and-predicting sklearn estimator as a Forecaster."""

    def __init__(self, name: str, estimator: object) -> None:
        self.name = name
        self._estimator = estimator

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        self._estimator.fit(x, y)  # type: ignore[attr-defined]
        return None

    def predict_growth(self, x: np.ndarray) -> np.ndarray:
        return np.asarray(self._estimator.predict(x), dtype=float)  # type: ignore[attr-defined]


def ridge(random_state: int = 0) -> Forecaster:
    """Ridge(alpha=1.0) after StandardScaler — the simplest learnable model.

    The scaler is inside the Pipeline so it is fit only on each origin's training pairs
    (no leakage). ``random_state`` is unused (Ridge's default solver is deterministic) but
    accepted for a uniform factory signature.
    """
    pipeline = Pipeline([("scaler", StandardScaler()), ("ridge", Ridge(alpha=1.0))])
    return _SklearnForecaster("ridge", pipeline)


def gradient_boosting(random_state: int = 0) -> Forecaster:
    """HistGradientBoostingRegressor — many small trees, each correcting the last."""
    estimator = HistGradientBoostingRegressor(max_iter=300, random_state=random_state)
    return _SklearnForecaster("gradient_boosting", estimator)


def mlp(random_state: int = 0) -> Forecaster:
    """The original idea done right: a small pooled MLP, honestly evaluated.

    Its internal early-stopping split is random within the training window; that only
    affects when training stops and never touches test data (documented in the report).
    """
    estimator = MLPRegressor(
        hidden_layer_sizes=(32, 16),
        max_iter=2000,
        early_stopping=True,
        random_state=random_state,
    )
    return _SklearnForecaster("mlp", estimator)


def baselines(horizon: int) -> list[Forecaster]:
    """The naive baselines for a given horizon (persistence first — it's the RelMAE ruler)."""
    return [Persistence(), Drift(horizon)]


def learned_models(random_state: int = 0) -> list[Forecaster]:
    """The three pooled scikit-learn models with fixed hyperparameters."""
    return [ridge(random_state), gradient_boosting(random_state), mlp(random_state)]


def growth_to_level(base: np.ndarray, growth: np.ndarray) -> np.ndarray:
    """Convert a growth-space forecast back to dollars: X̂ = base · exp(ĝ)."""
    level: np.ndarray = np.asarray(base, dtype=float) * np.exp(np.asarray(growth, dtype=float))
    return level


def predict_level(forecaster: Forecaster, x: np.ndarray, base: np.ndarray) -> np.ndarray:
    """Predict growth with ``forecaster`` and convert to level space using ``base`` = X(t)."""
    return growth_to_level(base, forecaster.predict_growth(x))
