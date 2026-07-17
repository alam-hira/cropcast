"""Render the results: a markdown report, a per-country CSV, and two charts.

The markdown is deterministic (all timestamps are injected, floats are fixed-precision),
so it can be checked byte-for-byte by a golden test. Every headline number in the README
comes from here — nothing is hand-typed. The report always shows, for each
(feature set, horizon, model): median RelMAE vs persistence, win rate, country count, and
an exact reconciliation line (constructed = evaluated + exclusions by named reason).
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass, field
from pathlib import Path

from cropcast.evaluate import EvaluationResult, ModelResult
from cropcast.panel import PanelReport

# Stable display order for models and feature sets in every table.
_MODEL_ORDER = ("persistence", "drift", "ridge", "gradient_boosting", "mlp")
_FS_ORDER = ("AR", "FULL")

_CHART_MEDIAN = "median_relmae_by_horizon.png"
_CHART_BY_YEAR = "pooled_relmae_by_year.png"
_COUNTRY_CSV = "results_by_country.csv"
_RESULTS_MD = "results.md"


@dataclass(frozen=True)
class ReportContext:
    """Provenance and headline selection needed to render the report.

    ``generated_at`` is injected (not read from the clock) so the output is reproducible
    and the golden test is byte-stable.
    """

    generated_at: str
    access_date: str
    panel: PanelReport
    attributions: list[str]
    headline_feature_set: str = "FULL"
    headline_horizon: int = 3
    headline_model: str = "gradient_boosting"
    headline_baseline: str = "persistence"


@dataclass(frozen=True)
class ReportArtifacts:
    """Paths written by :func:`write_report`."""

    markdown: Path
    country_csv: Path
    charts: list[Path] = field(default_factory=list)


def _sort_key(result: ModelResult) -> tuple[int, int, int]:
    return (
        _FS_ORDER.index(result.feature_set),
        result.horizon,
        _MODEL_ORDER.index(result.model),
    )


def _fmt_ratio(value: float) -> str:
    return "n/a" if math.isnan(value) else f"{value:.3f}"


def _fmt_pct(value: float) -> str:
    return "n/a" if math.isnan(value) else f"{value * 100:.1f}%"


def _fmt_exclusions(excluded: dict[str, int]) -> str:
    if not excluded:
        return "none"
    return "; ".join(f"{reason}={count}" for reason, count in sorted(excluded.items()))


def _pick_headline(result: EvaluationResult, context: ReportContext) -> ModelResult | None:
    """The configured headline result, falling back gracefully if it wasn't evaluated."""
    for feature_set in (context.headline_feature_set, "AR"):
        try:
            return result.get(feature_set, context.headline_horizon, context.headline_model)
        except KeyError:
            continue
    return result.results[0] if result.results else None


def render_markdown(result: EvaluationResult, context: ReportContext) -> str:
    """Render the full results report as a deterministic markdown string."""
    panel = context.panel
    ordered = sorted(result.results, key=_sort_key)
    lines: list[str] = []

    lines.append("# CropCast — Results")
    lines.append("")
    lines.append(
        f"_Generated: {context.generated_at}. FAOSTAT data accessed {context.access_date}._"
    )
    lines.append("")

    lines.append("## Data")
    lines.append("")
    lines.append(f"- Target item: **{panel.item}**")
    lines.append(f"- Panel window: **{panel.year_min}–{panel.year_max}**")
    lines.append(
        f"- Countries in panel: **{panel.countries_included}** "
        f"(of {panel.countries_considered} considered; "
        f"{panel.countries_excluded_insufficient} excluded for < {panel.min_valid_years} valid "
        f"years, {panel.aggregate_areas_excluded} regional aggregates and "
        f"{panel.noncountry_areas_excluded} nested/dissolved non-country areas removed)"
    )
    lines.append(
        f"- Valid observations in panel: **{panel.valid_observations_in_panel}** "
        f"(excluded: {panel.missing_value_observations} missing, "
        f"{panel.nonpositive_value_observations} nonpositive)"
    )
    lines.append("")

    lines.extend(_headline_section(result, context))
    lines.extend(_results_table(ordered))
    lines.extend(_year_breakdown_section(result, context))
    lines.extend(_reconciliation_table(ordered))
    lines.extend(_attribution_section(context))
    lines.extend(_files_section())

    return "\n".join(lines) + "\n"


def _headline_section(result: EvaluationResult, context: ReportContext) -> list[str]:
    headline = _pick_headline(result, context)
    lines = ["## Headline", ""]
    if headline is None:
        lines.append("_No results were produced._")
        lines.append("")
        return lines
    lines.append(
        f"At horizon **{headline.horizon}**, feature set **{headline.feature_set}**, "
        f"**{headline.model}** vs **{context.headline_baseline}**:"
    )
    lines.append("")
    lines.append(f"- Median RelMAE: **{_fmt_ratio(headline.median_rel_mae)}**")
    lines.append(f"- Win rate (share of countries beaten): **{_fmt_pct(headline.win_rate)}**")
    lines.append(f"- Countries scored: **{headline.n_countries}**")
    lines.append("")
    lines.append(
        "_RelMAE < 1.0 means the model beat persistence ('copy the old value'); "
        "= 1.0 ties it; > 1.0 is worse._"
    )
    lines.append("")
    return lines


def _results_table(ordered: list[ModelResult]) -> list[str]:
    lines = ["## Results by model × horizon × feature set", ""]
    lines.append("| Feature set | Horizon | Model | Median RelMAE | Win rate | Countries |")
    lines.append("|---|---|---|---|---|---|")
    for r in ordered:
        lines.append(
            f"| {r.feature_set} | {r.horizon} | {r.model} | "
            f"{_fmt_ratio(r.median_rel_mae)} | {_fmt_pct(r.win_rate)} | {r.n_countries} |"
        )
    lines.append("")
    return lines


def _year_breakdown_section(result: EvaluationResult, context: ReportContext) -> list[str]:
    headline = _pick_headline(result, context)
    lines = ["## Per-target-year breakdown (headline model)", ""]
    if headline is None or not headline.by_target_year:
        lines.append("_No per-year breakdown available._")
        lines.append("")
        return lines
    lines.append(
        f"Pooled RelMAE by target year for **{headline.model}** "
        f"({headline.feature_set}, horizon {headline.horizon}):"
    )
    lines.append("")
    lines.append("| Target year | Pooled RelMAE | Pairs |")
    lines.append("|---|---|---|")
    for yb in headline.by_target_year:
        lines.append(f"| {yb.target_year} | {_fmt_ratio(yb.pooled_rel_mae)} | {yb.n_pairs} |")
    lines.append("")
    return lines


def _reconciliation_table(ordered: list[ModelResult]) -> list[str]:
    lines = ["## Reconciliation", ""]
    lines.append(
        "Every constructed test pair is accounted for: constructed = evaluated + exclusions."
    )
    lines.append("")
    lines.append("| Feature set | Horizon | Model | Constructed | Evaluated | Exclusions |")
    lines.append("|---|---|---|---|---|---|")
    for r in ordered:
        rep = r.report
        lines.append(
            f"| {r.feature_set} | {r.horizon} | {r.model} | {rep.constructed} | "
            f"{rep.evaluated} | {_fmt_exclusions(rep.excluded_by_reason)} |"
        )
    lines.append("")
    return lines


def _csv_attribution_header(context: ReportContext) -> list[str]:
    """FAO's mandated citation lines, `#`-commented, for the top of the per-country CSV."""
    lines = [
        "# CropCast per-country scores. Derived from FAOSTAT data, used under CC BY 4.0.\n",
        "# FAO does not endorse this analysis. Source citations (FAO's mandated format):\n",
    ]
    lines.extend(f"#   {line}\n" for line in context.attributions)
    return lines


def _attribution_section(context: ReportContext) -> list[str]:
    lines = ["## Data attribution (FAOSTAT, CC BY 4.0)", ""]
    for line in context.attributions:
        lines.append(f"- {line}")
    lines.append("")
    return lines


def _files_section() -> list[str]:
    return [
        "## Files",
        "",
        f"- Per-country scores: `{_COUNTRY_CSV}` (FAO attribution in `#` comment lines at the "
        'top — read with e.g. `pandas.read_csv(..., comment="#")`)',
        f"- Charts: `{_CHART_MEDIAN}`, `{_CHART_BY_YEAR}`",
        "",
    ]


def _chart_credit(context: ReportContext) -> str:
    """One-line FAO credit stamped onto each chart.

    The charts travel on their own — embedded in a README, pasted into slides — so they
    carry the source and licence themselves rather than relying on a neighbouring file.
    """
    return f"Data: FAOSTAT (accessed {context.access_date}). Licence: CC-BY-4.0. Chart: CropCast."


def build_country_csv(result: EvaluationResult, context: ReportContext) -> str:
    """Render the full per-country scores as a deterministic CSV string.

    The file opens with `#` comment lines carrying FAO's mandated citation: this CSV is a
    derived work of CC BY 4.0 data and is committed (and read) as a standalone file, so the
    attribution travels with it rather than living only in a sibling document.
    """
    buffer = io.StringIO(newline="")
    for line in _csv_attribution_header(context):
        buffer.write(line)
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["feature_set", "horizon", "model", "area", "rel_mae", "n_pairs"])
    for r in sorted(result.results, key=_sort_key):
        for score in sorted(r.country_scores, key=lambda c: c.area):
            writer.writerow(
                [
                    r.feature_set,
                    r.horizon,
                    r.model,
                    score.area,
                    f"{score.rel_mae:.6f}",
                    score.n_pairs,
                ]
            )
    return buffer.getvalue()


def write_charts(result: EvaluationResult, out_dir: Path, context: ReportContext) -> list[Path]:
    """Write the two PNG charts; returns their paths. Uses the non-interactive Agg backend."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    median_path = out_dir / _CHART_MEDIAN
    year_path = out_dir / _CHART_BY_YEAR

    # Chart 1: median RelMAE by horizon, one line per model, for the headline feature set.
    feature_set = context.headline_feature_set
    if not any(r.feature_set == feature_set for r in result.results):
        feature_set = "AR"
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for model in _MODEL_ORDER:
        points = sorted(
            (r.horizon, r.median_rel_mae)
            for r in result.results
            if r.feature_set == feature_set
            and r.model == model
            and not math.isnan(r.median_rel_mae)
        )
        if points:
            xs, ys = zip(*points, strict=True)
            ax.plot(xs, ys, marker="o", label=model)
    ax.axhline(1.0, color="grey", linestyle="--", linewidth=1, label="persistence")
    ax.set_xlabel("Horizon (years ahead)")
    ax.set_ylabel("Median RelMAE vs persistence")
    ax.set_title(f"Median RelMAE by horizon ({feature_set} features)")
    ax.legend()
    fig.tight_layout()
    _stamp_credit(fig, context)
    fig.savefig(median_path, dpi=120)
    plt.close(fig)

    # Chart 2: pooled RelMAE by target year for the headline model.
    headline = _pick_headline(result, context)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    if headline is not None and headline.by_target_year:
        year_labels = [str(yb.target_year) for yb in headline.by_target_year]
        year_values = [yb.pooled_rel_mae for yb in headline.by_target_year]
        ax.bar(year_labels, year_values, color="#4C72B0")
        ax.axhline(1.0, color="grey", linestyle="--", linewidth=1)
        ax.set_title(
            f"Pooled RelMAE by target year — {headline.model} "
            f"({headline.feature_set}, h={headline.horizon})"
        )
    ax.set_xlabel("Target year")
    ax.set_ylabel("Pooled RelMAE vs persistence")
    fig.tight_layout()
    _stamp_credit(fig, context)
    fig.savefig(year_path, dpi=120)
    plt.close(fig)

    return [median_path, year_path]


def _stamp_credit(fig: object, context: ReportContext) -> None:
    """Add the FAO source/licence credit as a footer, and make room for it."""
    fig.subplots_adjust(bottom=0.18)  # type: ignore[attr-defined]
    fig.text(  # type: ignore[attr-defined]
        0.01, 0.01, _chart_credit(context), fontsize=6, color="#555555", ha="left", va="bottom"
    )


def write_report(
    result: EvaluationResult,
    context: ReportContext,
    out_dir: Path,
    *,
    charts: bool = True,
) -> ReportArtifacts:
    """Write results.md, the per-country CSV, and (optionally) the charts to ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = out_dir / _RESULTS_MD
    markdown_path.write_text(render_markdown(result, context), encoding="utf-8")
    csv_path = out_dir / _COUNTRY_CSV
    csv_path.write_text(build_country_csv(result, context), encoding="utf-8")
    chart_paths = write_charts(result, out_dir, context) if charts else []
    return ReportArtifacts(markdown=markdown_path, country_csv=csv_path, charts=chart_paths)
