"""Build the country-year export-value panel, with validity and completeness gates.

This turns the raw TCL trade rows into the clean panel the rest of the pipeline works
from. The rules follow the build plan (§4.1) and the project's fail-loud, never-fabricate
ethos:

* **Target series.** Export Value (1000 US$) of the total-agriculture aggregate item.
  The item is discovered by name (:func:`discover_aggregate_item`); if none exists we
  raise :class:`AggregateItemNotFoundError` rather than summing per-item rows (that unit-
  incompatible summing was a real failure of the 2024 project).
* **Per-country only.** FAOSTAT regional/economic-group areas (Area Code >= 5000) are
  excluded and counted, so the analysis is genuinely per-country — see docs/DECISIONS.md.
* **Window clip.** ``settings.year_min`` / ``settings.year_max`` (either optional) clip the
  panel to an inclusive year range before any counting; ``None`` uses the whole snapshot.
* **Validity.** An observation is valid iff its value exists and is > 0 (log-growth is
  undefined at zero; zero/negative values are excluded and counted, never patched).
* **Completeness gate.** A country enters the panel iff it has at least
  ``settings.min_valid_years`` valid years. Excluded countries are counted, not imputed.
* **Reconciliation.** Every observation is accounted for; the counts must balance or the
  build raises :class:`ReconciliationError`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd
from pydantic import BaseModel, ConfigDict

from cropcast.config import Settings
from cropcast.exceptions import (
    AggregateItemNotFoundError,
    CompletenessError,
    ReconciliationError,
    SchemaValidationError,
)

#: FAOSTAT element whose value is our forecasting target. The live TCL data spells it
#: "Export value" (lower-case v) — verified against the real file in step 11.
TARGET_ELEMENT = "Export value"

#: Area Code at or above which a FAOSTAT area is a regional/group aggregate, not a country.
AGGREGATE_AREA_CODE_MIN = 5000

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
) -> Panel:
    """Construct the export-value panel from loaded TCL rows. See the module docstring."""
    export = frame[frame["element"] == TARGET_ELEMENT]
    if item_override is not None:
        item = item_override
    else:
        item = discover_aggregate_item(_unique(export["item"]))

    selected = export[export["item"] == item].copy()
    # Apply the optional panel-window clip (inclusive) before anything else, so every
    # downstream count — totals, aggregate split, validity, the completeness gate, and
    # the reconciliation — is computed on the clipped window. None means "whole snapshot".
    if settings.year_min is not None:
        selected = selected[selected["year"] >= settings.year_min]
    if settings.year_max is not None:
        selected = selected[selected["year"] <= settings.year_max]
    if bool(selected.duplicated(["area", "year"]).any()):
        dup = selected[selected.duplicated(["area", "year"], keep=False)].iloc[0]
        raise SchemaValidationError(
            f"duplicate (area, year) for item {item!r}: {dup['area']!r} {int(dup['year'])}"
        )
    total_observations = len(selected)

    countries, aggregate_obs, aggregate_areas = _split_off_aggregates(selected)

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


def _unique(series: pd.Series) -> list[str]:
    # Categorical columns list *all* categories from .unique(); this returns only those
    # actually present, as plain strings.
    return [str(v) for v in pd.unique(series.astype("object"))]


def _split_off_aggregates(selected: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    """Return (country rows, #aggregate observations, #distinct aggregate areas)."""
    if "area_code" not in selected.columns:
        return selected, 0, 0
    is_aggregate = selected["area_code"].map(_is_aggregate_area_code)
    aggregates = selected[is_aggregate]
    countries = selected[~is_aggregate]
    return countries, len(aggregates), int(aggregates["area"].astype("object").nunique())


def _is_aggregate_area_code(code: object) -> bool:
    """True if the FAOSTAT area code denotes a regional/group aggregate (>= 5000)."""
    try:
        return int(str(code)) >= AGGREGATE_AREA_CODE_MIN
    except (TypeError, ValueError):
        return False


def _valid_year_counts(all_areas: pd.Series, valid: pd.DataFrame) -> dict[str, int]:
    """Map every considered country to its number of valid years (0 if it has none)."""
    counts = valid.groupby("area", observed=True)["year"].nunique()
    return {str(area): int(counts.get(area, 0)) for area in pd.unique(all_areas.astype("object"))}
