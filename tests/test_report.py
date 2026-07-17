"""Report tests: byte-stable golden markdown/CSV, chart writing, and edge branches."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from cropcast.config import Settings
from cropcast.evaluate import EvaluationResult, evaluate
from cropcast.panel import Panel, PanelReport
from cropcast.report import (
    ReportContext,
    build_country_csv,
    render_markdown,
    write_charts,
    write_report,
)

GOLDEN = Path(__file__).parent / "golden"


def _make_panel(data: dict[str, dict[int, float]], **report_overrides: object) -> Panel:
    rows = [{"area": c, "year": y, "value": v} for c, s in data.items() for y, v in s.items()]
    frame = (
        pd.DataFrame(rows, columns=["area", "year", "value"])
        .sort_values(["area", "year"])
        .reset_index(drop=True)
    )
    total = len(frame)
    n = frame["area"].nunique()
    fields: dict[str, object] = {
        "item": "Agricultural Products, Total",
        "year_min": int(frame["year"].min()),
        "year_max": int(frame["year"].max()),
        "min_valid_years": 12,
        "total_observations": total,
        "aggregate_areas_excluded": 1,
        "aggregate_observations_excluded": 21,
        "noncountry_areas_excluded": 0,
        "noncountry_observations_excluded": 0,
        "countries_considered": n + 1,
        "countries_included": n,
        "countries_excluded_insufficient": 1,
        "missing_value_observations": 2,
        "nonpositive_value_observations": 1,
        "valid_observations_in_panel": total,
        "valid_observations_excluded_by_gate": 13,
        "excluded_country_valid_years": {"Tinyland": 8},
    }
    fields.update(report_overrides)
    return Panel(observations=frame, report=PanelReport(**fields))  # type: ignore[arg-type]


def _expo(start: float, ratio: float, years: range) -> dict[int, float]:
    return {y: start * ratio ** (y - years.start) for y in years}


def _golden_fixture() -> tuple[EvaluationResult, ReportContext]:
    years = range(2000, 2021)
    panel = _make_panel(
        {"Alphaland": _expo(100.0, 1.10, years), "Betamar": _expo(200.0, 1.04, years)}
    )
    result = evaluate(panel, Settings(horizons=(1, 2, 3)), model_names=("persistence", "drift"))
    context = ReportContext(
        generated_at="2026-07-15T00:00:00Z",
        access_date="15 July 2026",
        panel=panel.report,
        attributions=[
            "FAO. 2025. FAOSTAT: Trade: Crops and livestock products. Accessed on 15 July 2026. "
            "https://example/tcl.zip Licence: CC-BY-4.0.",
            "FAO. 2026. FAOSTAT: Production: Production Indices. Accessed on 15 July 2026. "
            "https://example/qi.zip Licence: CC-BY-4.0.",
        ],
        headline_feature_set="AR",
        headline_horizon=3,
        headline_model="drift",
    )
    return result, context


def test_markdown_matches_golden_byte_for_byte() -> None:
    result, context = _golden_fixture()
    expected = (GOLDEN / "results.md").read_text(encoding="utf-8")
    assert render_markdown(result, context) == expected


def test_country_csv_matches_golden_byte_for_byte() -> None:
    result, context = _golden_fixture()
    expected = (GOLDEN / "results_by_country.csv").read_text(encoding="utf-8")
    assert build_country_csv(result, context) == expected


def test_country_csv_carries_fao_attribution() -> None:
    """The CSV is a committed, standalone derived work of CC BY 4.0 data — it must credit FAO.

    Regression test for the logic review: the CSV previously shipped with a bare header row
    and no source or licence anywhere in the file.
    """
    result, context = _golden_fixture()
    csv_text = build_country_csv(result, context)
    header = [line for line in csv_text.splitlines() if line.startswith("#")]
    assert any("CC BY 4.0" in line for line in header)
    assert all(f"#   {a}" in csv_text for a in context.attributions)  # FAO's mandated format
    # The data itself is still parseable, and the comments sit above the real header row.
    body = [line for line in csv_text.splitlines() if not line.startswith("#")]
    assert body[0] == "feature_set,horizon,model,area,rel_mae,n_pairs"


def test_write_report_creates_all_files(tmp_path: Path) -> None:
    result, context = _golden_fixture()
    artifacts = write_report(result, context, tmp_path)
    assert artifacts.markdown.exists()
    assert artifacts.country_csv.exists()
    assert len(artifacts.charts) == 2
    assert all(p.exists() and p.stat().st_size > 0 for p in artifacts.charts)


def test_write_report_can_skip_charts(tmp_path: Path) -> None:
    result, context = _golden_fixture()
    artifacts = write_report(result, context, tmp_path, charts=False)
    assert artifacts.charts == []
    assert artifacts.markdown.exists()


def test_headline_falls_back_when_configured_one_is_absent() -> None:
    result, context = _golden_fixture()
    # Ask for a FULL gradient_boosting headline that was never evaluated (AR/drift only).
    absent = ReportContext(
        generated_at=context.generated_at,
        access_date=context.access_date,
        panel=context.panel,
        attributions=context.attributions,
        headline_feature_set="FULL",
        headline_horizon=3,
        headline_model="gradient_boosting",
    )
    markdown = render_markdown(result, absent)
    # Falls back to the first available result rather than crashing.
    assert "## Headline" in markdown
    assert "No results were produced" not in markdown


def test_empty_results_render_gracefully(tmp_path: Path) -> None:
    _, context = _golden_fixture()
    empty = EvaluationResult(results=[])
    markdown = render_markdown(empty, context)
    assert "No results were produced." in markdown
    assert "No per-year breakdown available." in markdown
    # Charts still write (no data to plot) without error.
    charts = write_charts(empty, tmp_path, context)
    assert all(p.exists() for p in charts)


def test_all_constant_series_render_na_and_exclusions() -> None:
    years = range(2000, 2021)
    panel = _make_panel({"Flat": {y: 100.0 for y in years}})
    result = evaluate(panel, Settings(horizons=(1,)), model_names=("persistence",))
    context = ReportContext(
        generated_at="t",
        access_date="d",
        panel=panel.report,
        attributions=[],
        headline_feature_set="AR",
        headline_horizon=1,
        headline_model="persistence",
    )
    markdown = render_markdown(result, context)
    assert "n/a" in markdown  # median/win-rate are undefined with no scored countries
    assert "constant_series=" in markdown  # exclusions are named and counted
