"""Construct training/evaluation pairs from the panel: features, targets, exclusions.

A *pair* is one example: features observable at an origin year ``t`` and a target = what
the export value did ``h`` years later (build plan §4.2). Everything is in **log-growth
space** so that "exports grew ~8%" reads identically for the USA and Vanuatu.

For a country ``c`` with valid export values ``X_c(·)`` (all > 0, from the panel):

* **Target:** ``g = ln X(t+h) - ln X(t)``.
* **AR features** (the country's own recent history): the three most recent 1-year
  log-growths of exports — ``a1 = ln X(t) - ln X(t-1)``, ``a2 = ln X(t-1) - ln X(t-2)``,
  ``a3 = ln X(t-2) - ln X(t-3)``.
* **FULL features:** AR plus the same three 1-year log-growth lags of the production index
  (``p1..p3``) and of pesticide use (``q1..q3``) — 9 features. Comparing AR vs FULL is the
  built-in ablation: do the agronomic covariates add anything over export history alone?

A candidate pair is attempted for every origin ``t`` in each country's own observed span
where ``t-3`` and ``t+h`` both fall inside it. A pair is kept only if **every** raw value
it needs is valid; otherwise it is excluded and counted under exactly one reason (priority
order: missing target, missing base, missing AR lag, missing covariate, nonpositive
covariate). ``constructed = valid + Σ exclusions`` must hold or we raise
:class:`ReconciliationError`. No value is ever imputed.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict

from cropcast.exceptions import ReconciliationError, SchemaValidationError
from cropcast.panel import Panel

AR_FEATURES: tuple[str, ...] = ("a1", "a2", "a3")
FULL_FEATURES: tuple[str, ...] = ("a1", "a2", "a3", "p1", "p2", "p3", "q1", "q2", "q3")
FEATURE_SETS: tuple[str, ...] = ("AR", "FULL")

_COMMON_COLUMNS = ["area", "origin", "target_year", "horizon", "base", "target_value", "target"]

# Exclusion reasons, checked in this priority order when more than one applies.
REASON_MISSING_TARGET = "missing_target"
REASON_MISSING_BASE = "missing_base"
REASON_MISSING_AR_LAG = "missing_ar_lag"
REASON_MISSING_COVARIATE = "missing_covariate"
REASON_NONPOSITIVE_COVARIATE = "nonpositive_covariate"

# Years, relative to t, whose covariate value each FULL pair needs (for the 3 growth lags).
_COVARIATE_OFFSETS = (0, 1, 2, 3)


@dataclass(frozen=True)
class CovariateSpec:
    """How to select one covariate series from its domain frame."""

    code: str
    element: str  # matched as a substring (FAOSTAT element names carry a base-period suffix)
    item: str  # matched exactly


# Real FAOSTAT labels are confirmed at step 11; element is matched by substring so the
# "(2014-2016 = 100)" suffix on the production index does not have to be spelled out.
DEFAULT_PRODUCTION = CovariateSpec(
    "QI", element="Gross Production Index Number", item="Agriculture"
)
DEFAULT_PESTICIDE = CovariateSpec("RP", element="Agricultural Use", item="Pesticides (total)")


@dataclass(frozen=True)
class Covariates:
    """Per-country, per-year covariate values (present values only; sign preserved)."""

    production: dict[str, dict[int, float]]
    pesticide: dict[str, dict[int, float]]


class PairReport(BaseModel):
    """Counts for one (feature set, horizon): constructed, valid, and exclusions by reason."""

    model_config = ConfigDict(frozen=True)

    feature_set: str
    horizon: int
    constructed: int
    valid: int
    excluded_by_reason: dict[str, int]

    def check(self) -> None:
        """Raise ReconciliationError unless valid + all exclusions == constructed."""
        accounted = self.valid + sum(self.excluded_by_reason.values())
        if accounted != self.constructed:
            raise ReconciliationError(
                f"pair reconciliation failed for {self.feature_set} h={self.horizon}: "
                f"{accounted} accounted != {self.constructed} constructed"
            )


@dataclass(frozen=True)
class PairSet:
    """Valid pairs for one (feature set, horizon) plus the exclusion report.

    ``frame`` columns: area, origin, target_year, horizon, base (= X(t)),
    target_value (= X(t+h)), target (= g), and one column per feature name.
    """

    feature_set: str
    horizon: int
    feature_names: tuple[str, ...]
    frame: pd.DataFrame
    report: PairReport

    def matrix(self) -> tuple[np.ndarray, np.ndarray]:
        """Return (X, y): the feature matrix and the growth-space target vector."""
        x = self.frame[list(self.feature_names)].to_numpy(dtype=float)
        y = self.frame["target"].to_numpy(dtype=float)
        return x, y


def build_covariates(
    qi_frame: pd.DataFrame,
    rp_frame: pd.DataFrame,
    *,
    production: CovariateSpec = DEFAULT_PRODUCTION,
    pesticide: CovariateSpec = DEFAULT_PESTICIDE,
) -> Covariates:
    """Extract the two covariate series from their loaded domain frames."""
    return Covariates(
        production=_extract_series(qi_frame, production),
        pesticide=_extract_series(rp_frame, pesticide),
    )


def build_pairs(
    panel: Panel,
    horizon: int,
    feature_set: str,
    *,
    covariates: Covariates | None = None,
) -> PairSet:
    """Build all valid pairs for one horizon and feature set. See the module docstring."""
    if feature_set not in FEATURE_SETS:
        raise ValueError(f"unknown feature_set {feature_set!r}; expected one of {FEATURE_SETS}")
    if feature_set == "FULL" and covariates is None:
        raise ValueError("FULL feature set requires covariates")
    feature_names = AR_FEATURES if feature_set == "AR" else FULL_FEATURES

    records: list[dict[str, object]] = []
    reasons: Counter[str] = Counter()
    constructed = 0

    for country in panel.countries:
        series = panel.series(country)
        exports = {
            int(year): float(value)
            for year, value in zip(series.index.tolist(), series.tolist(), strict=True)
        }
        prod = covariates.production.get(country, {}) if covariates is not None else {}
        pest = covariates.pesticide.get(country, {}) if covariates is not None else {}
        years = sorted(exports)
        # Candidate origins: t-3 and t+h must both fall inside this country's span.
        for t in range(years[0] + 3, years[-1] - horizon + 1):
            constructed += 1
            reason = _classify(t, horizon, exports, prod, pest, feature_set)
            if reason is not None:
                reasons[reason] += 1
                continue
            records.append(_make_pair(country, t, horizon, exports, prod, pest, feature_set))

    frame = pd.DataFrame(records, columns=[*_COMMON_COLUMNS, *feature_names])
    report = PairReport(
        feature_set=feature_set,
        horizon=horizon,
        constructed=constructed,
        valid=len(records),
        excluded_by_reason=dict(reasons),
    )
    report.check()
    return PairSet(feature_set, horizon, feature_names, frame, report)


# --- internals ------------------------------------------------------------------------


def _classify(
    t: int,
    horizon: int,
    exports: Mapping[int, float],
    prod: Mapping[int, float],
    pest: Mapping[int, float],
    feature_set: str,
) -> str | None:
    """Return the exclusion reason for candidate origin ``t``, or None if the pair is valid."""
    if (t + horizon) not in exports:
        return REASON_MISSING_TARGET
    if t not in exports:
        return REASON_MISSING_BASE
    if any((t - k) not in exports for k in (1, 2, 3)):
        return REASON_MISSING_AR_LAG
    if feature_set == "FULL":
        for cov in (prod, pest):
            if any((t - k) not in cov for k in _COVARIATE_OFFSETS):
                return REASON_MISSING_COVARIATE
        for cov in (prod, pest):
            if any(cov[t - k] <= 0 for k in _COVARIATE_OFFSETS):
                return REASON_NONPOSITIVE_COVARIATE
    return None


def _make_pair(
    country: str,
    t: int,
    horizon: int,
    exports: Mapping[int, float],
    prod: Mapping[int, float],
    pest: Mapping[int, float],
    feature_set: str,
) -> dict[str, object]:
    base = exports[t]
    record: dict[str, object] = {
        "area": country,
        "origin": t,
        "target_year": t + horizon,
        "horizon": horizon,
        "base": base,
        "target_value": exports[t + horizon],
        "target": math.log(exports[t + horizon]) - math.log(base),
        "a1": math.log(exports[t]) - math.log(exports[t - 1]),
        "a2": math.log(exports[t - 1]) - math.log(exports[t - 2]),
        "a3": math.log(exports[t - 2]) - math.log(exports[t - 3]),
    }
    if feature_set == "FULL":
        p1, p2, p3 = _three_growths(prod, t)
        q1, q2, q3 = _three_growths(pest, t)
        record.update(p1=p1, p2=p2, p3=p3, q1=q1, q2=q2, q3=q3)
    return record


def _three_growths(series: Mapping[int, float], t: int) -> tuple[float, float, float]:
    """The three most recent 1-year log-growths of a covariate at origin ``t``."""
    return (
        math.log(series[t]) - math.log(series[t - 1]),
        math.log(series[t - 1]) - math.log(series[t - 2]),
        math.log(series[t - 2]) - math.log(series[t - 3]),
    )


def _extract_series(frame: pd.DataFrame, spec: CovariateSpec) -> dict[str, dict[int, float]]:
    """Build {area -> {year -> value}} for a covariate; missing (NaN) values are dropped."""
    element = frame["element"].astype("string")
    item = frame["item"].astype("string")
    mask = element.str.contains(spec.element, regex=False, na=False) & (item == spec.item)
    selected = frame[mask]
    if selected.empty:
        raise SchemaValidationError(
            f"no rows for covariate {spec.code}: element containing {spec.element!r} "
            f"and item {spec.item!r}"
        )
    if bool(selected.duplicated(["area", "year"]).any()):
        dup = selected[selected.duplicated(["area", "year"], keep=False)].iloc[0]
        raise SchemaValidationError(
            f"duplicate (area, year) for covariate {spec.code}: {dup['area']!r} {int(dup['year'])}"
        )
    out: dict[str, dict[int, float]] = {}
    for area, year, value in zip(
        selected["area"].astype("object"),
        selected["year"],
        selected["value"],
        strict=True,
    ):
        if pd.isna(value):
            continue
        out.setdefault(str(area), {})[int(year)] = float(value)
    return out
