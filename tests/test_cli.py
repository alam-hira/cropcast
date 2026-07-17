"""CLI tests: fetch|run|report run end-to-end offline on synthetic fixtures."""

from __future__ import annotations

import locale
from pathlib import Path
from typing import Any

import pytest

import synthetic
from cropcast import fetch
from cropcast.cli import _build_context, cmd_fetch, cmd_report, cmd_run, main
from cropcast.config import Settings
from cropcast.exceptions import CropCastError, DataFetchError
from cropcast.fetch import DomainArtifact
from cropcast.panel import PanelReport

_YEARS = range(2000, 2016)  # 16 years -> passes the default 12-year completeness gate


def _expo(start: float, ratio: float) -> list[tuple[int, float]]:
    return [(y, start * ratio ** (y - _YEARS.start)) for y in _YEARS]


def _tcl_rows() -> list[dict[str, str]]:
    agg = "Agricultural Products, Total"
    rows: list[dict[str, str]] = []
    for area, code, (start, ratio) in [
        ("Aland", "1", (100.0, 1.10)),
        ("Bland", "2", (200.0, 1.05)),
        ("Cland", "3", (50.0, 1.12)),
    ]:
        rows += [
            synthetic.obs(area, agg, "Export value", y, v, area_code=code)
            for y, v in _expo(start, ratio)
        ]
    # A regional aggregate (excluded) and a decoy element (filtered at load).
    rows += [
        synthetic.obs("World", agg, "Export value", y, v, area_code="5000")
        for y, v in _expo(9000.0, 1.03)
    ]
    rows += [
        synthetic.obs("Aland", agg, "Import value", y, v, area_code="1")
        for y, v in _expo(80.0, 1.04)
    ]
    return rows


def _qi_rows() -> list[dict[str, str]]:
    element = "Gross Production Index Number (2014-2016 = 100)"
    rows: list[dict[str, str]] = []
    for area, (start, ratio) in [
        ("Aland", (100.0, 1.02)),
        ("Bland", (100.0, 1.03)),
        ("Cland", (100.0, 1.01)),
    ]:
        rows += [
            synthetic.obs(area, "Agriculture", element, y, v, unit="index")
            for y, v in _expo(start, ratio)
        ]
    return rows


def _rp_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for area, (start, ratio) in [
        ("Aland", (10.0, 1.03)),
        ("Bland", (20.0, 1.02)),
        ("Cland", (5.0, 1.04)),
    ]:
        rows += [
            synthetic.obs(area, "Pesticides (total)", "Agricultural Use", y, v, unit="t")
            for y, v in _expo(start, ratio)
        ]
    return rows


@pytest.fixture
def offline_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Settings pointing at a tmp cache, with the network monkeypatched to fixture bytes."""
    settings = Settings(cache_dir=tmp_path / "cache")

    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    blobs = {
        "TCL": synthetic.write_zip(fixtures / "tcl.zip", _tcl_rows()).read_bytes(),
        "QI": synthetic.write_zip(fixtures / "qi.zip", _qi_rows()).read_bytes(),
        "RP": synthetic.write_zip(fixtures / "rp.zip", _rp_rows()).read_bytes(),
    }
    url_to_bytes = {d.bulk_url: blobs[d.code] for d in settings.domains}

    def fake_stream(url: str, dest: Path, **_: Any) -> None:
        dest.write_bytes(url_to_bytes[url])

    monkeypatch.setattr(fetch, "_stream_to_file", fake_stream)
    return settings


def test_full_pipeline_fetch_run_report(offline_settings: Settings, tmp_path: Path) -> None:
    assert cmd_fetch(offline_settings) == 0
    assert cmd_run(offline_settings, model_names=("persistence", "drift", "ridge")) == 0
    assert (offline_settings.cache_dir / "run_state.json").exists()

    out = tmp_path / "reports"
    assert cmd_report(offline_settings, out) == 0
    assert (out / "results.md").exists()
    assert (out / "results_by_country.csv").exists()
    assert (out / "median_relmae_by_horizon.png").exists()
    report_text = (out / "results.md").read_text(encoding="utf-8")
    assert "CropCast — Results" in report_text
    assert "Agricultural Products, Total" in report_text
    # Persistence-vs-persistence is exactly 1.0; drift is exact on exponential series.
    assert "| AR | 1 | persistence | 1.000 | 0.0% | 3 |" in report_text


def test_run_state_round_trips(offline_settings: Settings) -> None:
    cmd_fetch(offline_settings)
    cmd_run(offline_settings, model_names=("persistence", "drift"))
    from cropcast.cli import _read_state

    result, context = _read_state(offline_settings)
    drift_h3 = result.get("AR", 3, "drift")
    assert drift_h3.n_countries == 3
    assert drift_h3.median_rel_mae == pytest.approx(0.0, abs=1e-9)  # drift perfect on exponential
    assert context.access_date  # provenance survived serialization
    assert len(context.attributions) == 3


def test_run_prints_headline_when_available(
    offline_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    cmd_fetch(offline_settings)
    # gradient_boosting at h=3 FULL is the default headline; running it exercises the print.
    cmd_run(offline_settings, model_names=("persistence", "gradient_boosting"))
    assert "Headline (gradient_boosting" in capsys.readouterr().out


def test_dunder_main_module_imports() -> None:
    import cropcast.__main__ as entrypoint

    assert entrypoint.main is not None


def test_run_before_fetch_fails_loud(tmp_path: Path) -> None:
    settings = Settings(cache_dir=tmp_path / "empty")
    with pytest.raises(DataFetchError, match="run `cropcast fetch` first"):
        cmd_run(settings, model_names=("persistence",))


def test_report_before_run_fails_loud(tmp_path: Path) -> None:
    settings = Settings(cache_dir=tmp_path / "empty")
    with pytest.raises(CropCastError, match="run `cropcast run` first"):
        cmd_report(settings, tmp_path / "reports")


def test_main_dispatches_all_subcommands(
    offline_settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # main() builds Settings.from_env(); point it at the same tmp cache and one horizon.
    monkeypatch.setenv("CROPCAST_CACHE_DIR", str(offline_settings.cache_dir))
    monkeypatch.setenv("CROPCAST_HORIZONS", "1")
    out = tmp_path / "out"

    assert main(["fetch"]) == 0
    assert main(["run", "--models", "persistence,drift,ridge"]) == 0
    assert main(["report", "--out", str(out)]) == 0
    assert (out / "results.md").exists()


def test_main_run_with_default_models_and_item_override(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Exercises the default-model path (incl. MLP) and --item, bounded to one horizon.
    monkeypatch.setenv("CROPCAST_CACHE_DIR", str(offline_settings.cache_dir))
    monkeypatch.setenv("CROPCAST_HORIZONS", "1")
    assert main(["fetch"]) == 0
    assert main(["run", "--item", "Agricultural Products, Total"]) == 0


def _set_first_available_locale(candidates: tuple[str, ...]) -> str | None:
    """Set LC_TIME to the first working locale in ``candidates``; return it, or None."""
    for candidate in candidates:
        try:
            locale.setlocale(locale.LC_TIME, candidate)
            return candidate
        except locale.Error:
            continue
    return None


def _stub_panel() -> PanelReport:
    """A structurally-valid PanelReport for tests that only pass it through untouched."""
    return PanelReport(
        item="Agricultural Products, Total",
        year_min=2000,
        year_max=2015,
        min_valid_years=12,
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


def test_fao_citation_month_is_english_under_foreign_locale() -> None:
    """The FAO citation access-date must render an English month whatever the runner's locale.

    ``strftime("%B")`` honours ``LC_TIME``: on a French CI machine it emits "juillet" and
    breaks FAO's mandated English citation format. This drives the real citation-building
    path (``_build_context``) under a French locale and asserts the month stays English.
    """
    original = locale.setlocale(locale.LC_TIME)
    try:
        french = _set_first_available_locale(("fr_FR", "fr_FR.UTF-8", "French_France"))
        if french is None:
            pytest.skip("no French LC_TIME locale available on this machine")
        artifact = DomainArtifact(
            code="QI",
            name="Production: Production Indices",
            url="https://example.org/qi.zip",
            path=Path("qi.zip"),
            sha256="0" * 64,
            size_bytes=1,
            fetched_at="2026-07-15",
        )
        context = _build_context(Settings(), _stub_panel(), {"QI": artifact})
    finally:
        locale.setlocale(locale.LC_TIME, original)

    assert context.access_date == "15 July 2026"  # English, never "15 juillet 2026"
    assert all("15 July 2026" in attribution for attribution in context.attributions)
    assert all("juillet" not in attribution for attribution in context.attributions)
