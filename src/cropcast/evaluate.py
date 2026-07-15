"""Rolling-origin backtesting and scale-aware, per-country scoring.

*Rolling origin* means: repeatedly pretend "today" is some past year ``T``, train only on
what was observable by ``T``, forecast forward, then roll ``T`` on (build plan §4.5). For a
horizon ``h`` we use the last ``K`` origins ``T`` with ``T + h`` still inside the snapshot;
fewer than ``min_origins`` of them raises :class:`DegenerateEvaluationError`.

For each origin ``T`` the split is leakage-free **by construction**: training pairs are
those whose target year ``t + h <= T`` (fully observed by ``T``); the test pairs are those
originating at ``T`` (their target ``T + h`` lies in the future). A dedicated tripwire test
checks that no training pair's target year exceeds its origin.

Scoring is a per-country MASE-style ratio against persistence, in level space (dollars):

    RelMAE_c = Σ|X̂_model − X| / Σ|X̂_persistence − X|

summed over country ``c``'s test pairs across all origins. **< 1 means the model beat
"copy the old value" for that country.** A country whose persistence error is exactly 0
(a constant series) has no denominator and is excluded from the ratios and counted. Every
test pair at the evaluation origins is accounted for — evaluated, or excluded with a named
reason — and :meth:`EvalReport.check` raises :class:`ReconciliationError` if they don't sum.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict

from cropcast.config import Settings
from cropcast.exceptions import DegenerateEvaluationError, ReconciliationError
from cropcast.features import Covariates, PairSet, build_pairs
from cropcast.models import (
    Drift,
    Forecaster,
    Persistence,
    gradient_boosting,
    growth_to_level,
    mlp,
    ridge,
)
from cropcast.panel import Panel

# Number of export log-growth history years an origin needs (a3 reaches back to t-3).
_HISTORY_YEARS = 3

DEFAULT_MODEL_NAMES: tuple[str, ...] = ("persistence", "drift", "ridge", "gradient_boosting", "mlp")

# Exclusion reasons for the evaluation-level reconciliation.
REASON_NO_TRAINING = "origin_no_training"  # ML origin with no training pairs yet
REASON_CONSTANT_SERIES = "constant_series"  # country with zero persistence error (no denominator)


@dataclass(frozen=True)
class _ModelSpec:
    name: str
    needs_fit: bool  # baselines don't learn from the pooled training set
    factory: Callable[[], Forecaster]


@dataclass(frozen=True)
class CountryScore:
    """One country's RelMAE against persistence over its evaluated test pairs."""

    area: str
    rel_mae: float
    n_pairs: int


@dataclass(frozen=True)
class YearBreakdown:
    """Pooled RelMAE for one target year (so COVID-era 2020-21 targets stay visible)."""

    target_year: int
    pooled_rel_mae: float  # NaN if that year's persistence error is 0
    n_pairs: int


class EvalReport(BaseModel):
    """Reconciliation counts for one (feature set, horizon, model)."""

    model_config = ConfigDict(frozen=True)

    feature_set: str
    horizon: int
    model: str
    origins: tuple[int, ...]
    constructed: int
    evaluated: int
    excluded_by_reason: dict[str, int]

    def check(self) -> None:
        """Raise ReconciliationError unless evaluated + all exclusions == constructed."""
        accounted = self.evaluated + sum(self.excluded_by_reason.values())
        if accounted != self.constructed:
            raise ReconciliationError(
                f"evaluation reconciliation failed for {self.model} {self.feature_set} "
                f"h={self.horizon}: {accounted} accounted != {self.constructed} constructed"
            )


@dataclass(frozen=True)
class ModelResult:
    """Everything the report needs for one (feature set, horizon, model)."""

    feature_set: str
    horizon: int
    model: str
    origins: tuple[int, ...]
    country_scores: list[CountryScore]
    median_rel_mae: float
    win_rate: float
    n_countries: int
    by_target_year: list[YearBreakdown]
    report: EvalReport


@dataclass(frozen=True)
class EvaluationResult:
    """All model results for one panel, across horizons and feature sets."""

    results: list[ModelResult]

    def get(self, feature_set: str, horizon: int, model: str) -> ModelResult:
        for result in self.results:
            if (result.feature_set, result.horizon, result.model) == (feature_set, horizon, model):
                return result
        raise KeyError((feature_set, horizon, model))


def rolling_origins(panel: Panel, horizon: int, settings: Settings) -> tuple[int, ...]:
    """The last ``settings.n_origins`` forecast origins for this horizon (ascending).

    An origin ``T`` needs three years of history (``T-3 >= year_min``) and an observed
    target (``T+h <= year_max``). Fewer than ``settings.min_origins`` such origins raises
    :class:`DegenerateEvaluationError`.
    """
    earliest = panel.report.year_min + _HISTORY_YEARS
    latest = panel.report.year_max - horizon
    all_origins = [t for t in range(latest, earliest - 1, -1)]  # most recent first
    chosen = sorted(all_origins[: settings.n_origins])
    if len(chosen) < settings.min_origins:
        raise DegenerateEvaluationError(
            f"only {len(chosen)} rolling origins available for horizon {horizon} "
            f"(need >= {settings.min_origins}); window is "
            f"[{panel.report.year_min}, {panel.report.year_max}]"
        )
    return tuple(chosen)


def split_train_test(frame: pd.DataFrame, origin: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Leakage-free split at ``origin`` T: train = target_year <= T, test = origin == T."""
    train = frame[frame["target_year"] <= origin]
    test = frame[frame["origin"] == origin]
    return train, test


def evaluate(
    panel: Panel,
    settings: Settings,
    *,
    covariates: Covariates | None = None,
    model_names: Sequence[str] = DEFAULT_MODEL_NAMES,
) -> EvaluationResult:
    """Run the full rolling-origin evaluation across horizons, feature sets, and models.

    FULL-feature evaluation only runs when ``covariates`` are supplied. ``model_names``
    selects which models to run (tests use a subset to stay fast).
    """
    feature_sets = ("AR",) if covariates is None else ("AR", "FULL")
    results: list[ModelResult] = []
    for horizon in settings.horizons:
        origins = rolling_origins(panel, horizon, settings)
        specs = [s for s in _model_specs(horizon, settings) if s.name in model_names]
        for feature_set in feature_sets:
            pairs = build_pairs(panel, horizon, feature_set, covariates=covariates)
            for spec in specs:
                results.append(_evaluate_one(pairs, spec, origins))
    return EvaluationResult(results=results)


# --- internals ------------------------------------------------------------------------


def _model_specs(horizon: int, settings: Settings) -> list[_ModelSpec]:
    seed = settings.random_state
    return [
        _ModelSpec("persistence", needs_fit=False, factory=Persistence),
        _ModelSpec("drift", needs_fit=False, factory=lambda: Drift(horizon)),
        _ModelSpec("ridge", needs_fit=True, factory=lambda: ridge(seed)),
        _ModelSpec("gradient_boosting", needs_fit=True, factory=lambda: gradient_boosting(seed)),
        _ModelSpec("mlp", needs_fit=True, factory=lambda: mlp(seed)),
    ]


def _evaluate_one(pairs: PairSet, spec: _ModelSpec, origins: tuple[int, ...]) -> ModelResult:
    frame = pairs.frame
    features = list(pairs.feature_names)
    constructed = int(frame["origin"].isin(origins).sum())

    # (area, target_year, |model_err|, |persist_err|) for every predicted test pair.
    records: list[tuple[str, int, float, float]] = []
    excluded: Counter[str] = Counter()

    for origin in origins:
        train, test = split_train_test(frame, origin)
        if test.empty:
            continue
        if spec.needs_fit and train.empty:
            excluded[REASON_NO_TRAINING] += len(test)
            continue
        model = spec.factory()
        model.fit(train[features].to_numpy(dtype=float), train["target"].to_numpy(dtype=float))

        base = test["base"].to_numpy(dtype=float)
        actual = test["target_value"].to_numpy(dtype=float)
        predicted = growth_to_level(
            base, model.predict_growth(test[features].to_numpy(dtype=float))
        )
        model_err = np.abs(predicted - actual)
        persist_err = np.abs(base - actual)  # persistence forecast is X(t) = base
        for area, target_year, m_err, p_err in zip(
            test["area"].astype("object"), test["target_year"], model_err, persist_err, strict=True
        ):
            records.append((str(area), int(target_year), float(m_err), float(p_err)))

    return _summarize(pairs, spec, origins, constructed, records, excluded)


def _summarize(
    pairs: PairSet,
    spec: _ModelSpec,
    origins: tuple[int, ...],
    constructed: int,
    records: list[tuple[str, int, float, float]],
    excluded: Counter[str],
) -> ModelResult:
    country_model: dict[str, float] = defaultdict(float)
    country_persist: dict[str, float] = defaultdict(float)
    country_n: dict[str, int] = defaultdict(int)
    for area, _year, m_err, p_err in records:
        country_model[area] += m_err
        country_persist[area] += p_err
        country_n[area] += 1

    country_scores: list[CountryScore] = []
    evaluated_areas: set[str] = set()
    constant_pairs = 0
    for area in sorted(country_n):
        denom = country_persist[area]
        if denom == 0:  # constant series: no ratio possible
            constant_pairs += country_n[area]
            continue
        country_scores.append(CountryScore(area, country_model[area] / denom, country_n[area]))
        evaluated_areas.add(area)
    if constant_pairs:
        excluded[REASON_CONSTANT_SERIES] += constant_pairs

    rels = [cs.rel_mae for cs in country_scores]
    median_rel = float(np.median(rels)) if rels else float("nan")
    win_rate = float(np.mean([r < 1.0 for r in rels])) if rels else float("nan")

    report = EvalReport(
        feature_set=pairs.feature_set,
        horizon=pairs.horizon,
        model=spec.name,
        origins=origins,
        constructed=constructed,
        evaluated=sum(cs.n_pairs for cs in country_scores),
        excluded_by_reason=dict(excluded),
    )
    report.check()

    return ModelResult(
        feature_set=pairs.feature_set,
        horizon=pairs.horizon,
        model=spec.name,
        origins=origins,
        country_scores=country_scores,
        median_rel_mae=median_rel,
        win_rate=win_rate,
        n_countries=len(country_scores),
        by_target_year=_year_breakdown(records, evaluated_areas),
        report=report,
    )


def _year_breakdown(
    records: list[tuple[str, int, float, float]], evaluated_areas: set[str]
) -> list[YearBreakdown]:
    """Pooled RelMAE per target year, over the evaluated (non-constant) countries only."""
    year_model: dict[int, float] = defaultdict(float)
    year_persist: dict[int, float] = defaultdict(float)
    year_n: dict[int, int] = defaultdict(int)
    for area, year, m_err, p_err in records:
        if area not in evaluated_areas:
            continue
        year_model[year] += m_err
        year_persist[year] += p_err
        year_n[year] += 1
    breakdown = []
    for year in sorted(year_n):
        denom = year_persist[year]
        pooled = year_model[year] / denom if denom > 0 else float("nan")
        breakdown.append(YearBreakdown(year, pooled, year_n[year]))
    return breakdown
