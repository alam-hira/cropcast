"""Command-line interface: ``cropcast fetch | run | report``.

The three subcommands form the pipeline:

* **fetch** — download the FAOSTAT bulk ZIPs into the cache (the only networked step).
* **run** — load the cached data, build the panel and features, run the rolling-origin
  evaluation, and write a JSON *run state* into the cache. Offline once fetched.
* **report** — read the run state and write ``reports/results.md``, the per-country CSV,
  and the charts. Offline.

The run state is plain JSON (not a pickle) so it can be inspected, and so ``report`` never
has to recompute the evaluation. Only ``fetch`` touches the network; ``run`` and ``report``
read local files, which is what lets the test suite exercise the whole CLI offline.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cropcast.config import Settings
from cropcast.evaluate import (
    DEFAULT_MODEL_NAMES,
    CountryScore,
    EvalReport,
    EvaluationResult,
    ModelResult,
    YearBreakdown,
    evaluate,
)
from cropcast.exceptions import CropCastError
from cropcast.features import build_covariates
from cropcast.fetch import DomainArtifact, cached_artifacts, fetch_all
from cropcast.load import load_all
from cropcast.panel import TARGET_ELEMENT, PanelReport, build_panel
from cropcast.report import ReportContext, write_report

_STATE_FILE = "run_state.json"
_PRODUCTION_CODE = "QI"
_PESTICIDE_CODE = "RP"

# Each domain's "year of last update", verified in step 1 (see docs/DATA_SOURCES.md), used
# only for the FAO-mandated citation year. Re-verify if the cache is refreshed much later.
_SOURCE_UPDATE_YEARS = {"TCL": "2025", "QI": "2026", "RP": "2025"}

# English month names for the citation access-date. We deliberately do NOT use
# strftime("%B"): that honours the runner's LC_TIME locale, so a French CI machine would
# emit e.g. "15 juillet 2026" and break FAO's mandated English citation format. Looking the
# name up keeps the date English on every machine.
_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``cropcast`` console script."""
    parser = argparse.ArgumentParser(prog="cropcast", description=__doc__.split("\n")[0])
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("fetch", help="download FAOSTAT bulk data into the cache (network)")

    run_parser = subparsers.add_parser("run", help="build the panel, backtest, and score")
    run_parser.add_argument("--item", default=None, help="override the target aggregate item")
    run_parser.add_argument(
        "--models",
        default=None,
        help="comma-separated subset of models to run (default: all)",
    )

    report_parser = subparsers.add_parser("report", help="write reports/ from the last run")
    report_parser.add_argument(
        "--out", default=Path("reports"), type=Path, help="output directory (default: reports)"
    )

    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "fetch":
        return cmd_fetch(settings)
    if args.command == "run":
        models = tuple(args.models.split(",")) if args.models else DEFAULT_MODEL_NAMES
        return cmd_run(settings, item_override=args.item, model_names=models)
    return cmd_report(settings, args.out)  # "report"


def cmd_fetch(settings: Settings) -> int:
    """Download every configured domain into the cache."""
    print("Fetching FAOSTAT bulk data (this downloads large files once and caches them)...")
    for code, artifact in fetch_all(settings).items():
        size_mb = artifact.size_bytes / 1e6
        print(f"  {code}: {size_mb:8.1f} MB  sha256 {artifact.sha256[:12]}…  -> {artifact.path}")
    print("Done. Next: cropcast run")
    return 0


def cmd_run(
    settings: Settings,
    *,
    item_override: str | None = None,
    model_names: Sequence[str] = DEFAULT_MODEL_NAMES,
) -> int:
    """Build the panel and features from cached data, evaluate, and save the run state."""
    artifacts = cached_artifacts(settings)
    frames = load_all(artifacts, elements={settings.target_domain.code: {TARGET_ELEMENT}})

    # verify_deny_list=True: this is the real FAOSTAT path, and the only one where the
    # non-country deny-list's assumptions about FAO's area structure are meaningful to check.
    panel = build_panel(
        frames[settings.target_domain.code],
        settings,
        item_override=item_override,
        verify_deny_list=True,
    )
    covariates = build_covariates(frames[_PRODUCTION_CODE], frames[_PESTICIDE_CODE])
    result = evaluate(panel, settings, covariates=covariates, model_names=model_names)

    context = _build_context(settings, panel.report, artifacts)
    _write_state(settings, result, context)

    print(
        f"Panel: {panel.report.countries_included} countries, "
        f"item '{panel.report.item}', window {panel.report.year_min}-{panel.report.year_max}."
    )
    print(f"Evaluated {len(result.results)} (feature set × horizon × model) combinations.")
    _print_headline(result, context)
    print(f"Run state written to {settings.cache_dir / _STATE_FILE}. Next: cropcast report")
    return 0


def cmd_report(settings: Settings, out_dir: Path) -> int:
    """Render the report files from the saved run state."""
    result, context = _read_state(settings)
    artifacts = write_report(result, context, out_dir)
    print(f"Wrote {artifacts.markdown}")
    print(f"Wrote {artifacts.country_csv}")
    for chart in artifacts.charts:
        print(f"Wrote {chart}")
    return 0


# --- run-state serialization (plain JSON, inspectable, no pickle) ----------------------


def _format_access_date(access_iso: str) -> str:
    """Render an ISO ``YYYY-MM-DD`` date as ``DD Month YYYY`` with an English month name.

    Uses :data:`_MONTHS` rather than ``strftime("%B")`` so the FAO citation stays in English
    regardless of the runner's locale (see the note on ``_MONTHS``).
    """
    day = datetime.strptime(access_iso, "%Y-%m-%d")
    return f"{day.day:02d} {_MONTHS[day.month - 1]} {day.year}"


def _build_context(
    settings: Settings, panel: PanelReport, artifacts: dict[str, DomainArtifact]
) -> ReportContext:
    access_iso = max(a.fetched_at for a in artifacts.values())
    access_date = _format_access_date(access_iso)
    attributions = [
        f"FAO. {_SOURCE_UPDATE_YEARS.get(d.code, '')}. FAOSTAT: {d.name}. "
        f"Accessed on {access_date}. {d.bulk_url} Licence: CC-BY-4.0."
        for d in settings.domains
    ]
    return ReportContext(
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        access_date=access_date,
        panel=panel,
        attributions=attributions,
    )


def _write_state(settings: Settings, result: EvaluationResult, context: ReportContext) -> None:
    state = {
        "context": _context_to_dict(context),
        "results": [_model_result_to_dict(r) for r in result.results],
    }
    settings.cache_dir.mkdir(parents=True, exist_ok=True)
    (settings.cache_dir / _STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")


def _read_state(settings: Settings) -> tuple[EvaluationResult, ReportContext]:
    path = settings.cache_dir / _STATE_FILE
    if not path.exists():
        raise CropCastError(f"no run state at {path}; run `cropcast run` first")
    state = json.loads(path.read_text(encoding="utf-8"))
    result = EvaluationResult(results=[_model_result_from_dict(r) for r in state["results"]])
    return result, _context_from_dict(state["context"])


def _context_to_dict(context: ReportContext) -> dict[str, object]:
    return {
        "generated_at": context.generated_at,
        "access_date": context.access_date,
        "panel": context.panel.model_dump(),
        "attributions": context.attributions,
        "headline_feature_set": context.headline_feature_set,
        "headline_horizon": context.headline_horizon,
        "headline_model": context.headline_model,
        "headline_baseline": context.headline_baseline,
    }


def _context_from_dict(data: dict[str, Any]) -> ReportContext:
    return ReportContext(
        generated_at=str(data["generated_at"]),
        access_date=str(data["access_date"]),
        panel=PanelReport(**data["panel"]),
        attributions=list(data["attributions"]),
        headline_feature_set=str(data["headline_feature_set"]),
        headline_horizon=int(data["headline_horizon"]),
        headline_model=str(data["headline_model"]),
        headline_baseline=str(data["headline_baseline"]),
    )


def _model_result_to_dict(result: ModelResult) -> dict[str, object]:
    return {
        "feature_set": result.feature_set,
        "horizon": result.horizon,
        "model": result.model,
        "origins": list(result.origins),
        "country_scores": [
            {"area": c.area, "rel_mae": c.rel_mae, "n_pairs": c.n_pairs}
            for c in result.country_scores
        ],
        "median_rel_mae": result.median_rel_mae,
        "win_rate": result.win_rate,
        "n_countries": result.n_countries,
        "by_target_year": [
            {"target_year": y.target_year, "pooled_rel_mae": y.pooled_rel_mae, "n_pairs": y.n_pairs}
            for y in result.by_target_year
        ],
        "report": result.report.model_dump(),
    }


def _model_result_from_dict(data: dict[str, Any]) -> ModelResult:
    scores = [CountryScore(**c) for c in data["country_scores"]]
    years = [YearBreakdown(**y) for y in data["by_target_year"]]
    return ModelResult(
        feature_set=str(data["feature_set"]),
        horizon=int(data["horizon"]),
        model=str(data["model"]),
        origins=tuple(data["origins"]),
        country_scores=scores,
        median_rel_mae=float(data["median_rel_mae"]),
        win_rate=float(data["win_rate"]),
        n_countries=int(data["n_countries"]),
        by_target_year=years,
        report=EvalReport(**data["report"]),
    )


def _print_headline(result: EvaluationResult, context: ReportContext) -> None:
    try:
        headline = result.get(
            context.headline_feature_set, context.headline_horizon, context.headline_model
        )
    except KeyError:
        return
    print(
        f"Headline ({headline.model}, {headline.feature_set}, h={headline.horizon}): "
        f"median RelMAE {headline.median_rel_mae:.3f}, "
        f"win rate {headline.win_rate:.1%}, {headline.n_countries} countries."
    )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
