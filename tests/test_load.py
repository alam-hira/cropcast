"""Load tests — parse validated frames from synthetic ZIPs; malformed input fails loud."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import synthetic
from cropcast import load as load_module
from cropcast.exceptions import SchemaValidationError
from cropcast.fetch import DomainArtifact
from cropcast.load import load_all, load_domain

_REQUIRED_ONLY = ["Area", "Item", "Element", "Year", "Unit", "Value"]


def _valid_rows() -> list[dict[str, str]]:
    return [
        synthetic.obs("Atlantis", "Agricultural Products, Total", "Export Value", 2000, 100.0),
        synthetic.obs("Atlantis", "Agricultural Products, Total", "Export Value", 2001, 110.0),
        synthetic.obs("Atlantis", "Agricultural Products, Total", "Import Value", 2000, 50.0),
        synthetic.obs("Brobdingnag", "Agricultural Products, Total", "Export Value", 2000, 900.0),
    ]


def test_loads_valid_zip_with_expected_columns_and_types(tmp_path: Path) -> None:
    zip_path = synthetic.write_zip(tmp_path / "tcl.zip", _valid_rows())
    frame = load_domain(zip_path, "TCL")

    assert list(frame.columns[:6]) == ["area", "item", "element", "year", "unit", "value"]
    assert frame["year"].dtype == np.int64
    assert frame["value"].dtype == np.float64
    assert isinstance(frame["area"].dtype, pd.CategoricalDtype)
    assert len(frame) == 4
    row = frame[(frame["area"] == "Atlantis") & (frame["year"] == 2001)].iloc[0]
    assert row["element"] == "Export Value"
    assert row["value"] == pytest.approx(110.0)


def test_optional_code_columns_are_carried_through(tmp_path: Path) -> None:
    zip_path = synthetic.write_zip(tmp_path / "tcl.zip", _valid_rows())
    frame = load_domain(zip_path, "TCL")
    assert {"area_code", "item_code", "element_code", "flag"} <= set(frame.columns)


def test_elements_filter_keeps_only_requested(tmp_path: Path) -> None:
    zip_path = synthetic.write_zip(tmp_path / "tcl.zip", _valid_rows())
    frame = load_domain(zip_path, "TCL", elements={"Export Value"})
    assert set(frame["element"].unique()) == {"Export Value"}
    assert len(frame) == 3


def test_blank_value_becomes_nan_not_error(tmp_path: Path) -> None:
    rows = [
        synthetic.obs("Atlantis", "Total", "Export Value", 2000, 100.0),
        synthetic.obs("Atlantis", "Total", "Export Value", 2001, None),  # missing data
    ]
    zip_path = synthetic.write_zip(tmp_path / "tcl.zip", rows)
    frame = load_domain(zip_path, "TCL")
    assert frame["value"].isna().sum() == 1
    assert frame.loc[frame["year"] == 2000, "value"].iloc[0] == pytest.approx(100.0)


def test_only_required_columns_still_loads(tmp_path: Path) -> None:
    rows = _valid_rows()
    zip_path = synthetic.write_zip(tmp_path / "min.zip", rows, columns=_REQUIRED_ONLY)
    frame = load_domain(zip_path, "TCL")
    assert len(frame) == 4
    assert "area_code" not in frame.columns


def test_missing_required_column_raises(tmp_path: Path) -> None:
    columns = [c for c in _REQUIRED_ONLY if c != "Value"]
    zip_path = synthetic.write_zip(tmp_path / "bad.zip", _valid_rows(), columns=columns)
    with pytest.raises(SchemaValidationError, match="missing required column"):
        load_domain(zip_path, "TCL")


def test_non_numeric_value_raises_naming_row(tmp_path: Path) -> None:
    rows = [
        synthetic.obs("Atlantis", "Total", "Export Value", 2000, 100.0),
        {**synthetic.obs("Atlantis", "Total", "Export Value", 2001, 1.0), "Value": "not-a-number"},
    ]
    zip_path = synthetic.write_zip(tmp_path / "bad.zip", rows)
    with pytest.raises(SchemaValidationError, match="non-numeric Value at data row 1"):
        load_domain(zip_path, "TCL")


def test_blank_area_raises_naming_row(tmp_path: Path) -> None:
    rows = [
        synthetic.obs("Atlantis", "Total", "Export Value", 2000, 100.0),
        {**synthetic.obs("Atlantis", "Total", "Export Value", 2001, 1.0), "Area": "   "},
    ]
    zip_path = synthetic.write_zip(tmp_path / "bad.zip", rows)
    with pytest.raises(SchemaValidationError, match="blank area at data row 1"):
        load_domain(zip_path, "TCL")


def test_non_integer_year_raises(tmp_path: Path) -> None:
    rows = [{**synthetic.obs("Atlantis", "Total", "Export Value", 2000, 1.0), "Year": "19x0"}]
    zip_path = synthetic.write_zip(tmp_path / "bad.zip", rows)
    with pytest.raises(SchemaValidationError, match="non-integer Year at data row 0"):
        load_domain(zip_path, "TCL")


def test_single_non_normalized_csv_member_is_used(tmp_path: Path) -> None:
    # When the ZIP has one CSV whose name lacks "(Normalized)", use it anyway.
    zip_path = synthetic.write_zip(tmp_path / "d.zip", _valid_rows(), member="data.csv")
    frame = load_domain(zip_path, "TCL")
    assert len(frame) == 4


def test_no_csv_member_raises(tmp_path: Path) -> None:
    import zipfile

    zip_path = tmp_path / "empty.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("readme.txt", "no data here")
    with pytest.raises(SchemaValidationError, match="no .csv member"):
        load_domain(zip_path, "TCL")


def test_ambiguous_multiple_csv_members_raises(tmp_path: Path) -> None:
    import zipfile

    zip_path = tmp_path / "ambiguous.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("part_one.csv", "Area,Item,Element,Year,Unit,Value\n")
        archive.writestr("part_two.csv", "Area,Item,Element,Year,Unit,Value\n")
    with pytest.raises(SchemaValidationError, match="cannot pick a single data CSV"):
        load_domain(zip_path, "TCL")


def test_latin1_encoding_is_detected(tmp_path: Path) -> None:
    # 'Côte d'Ivoire'-style non-ASCII names appear in real FAOSTAT files (cp1252/latin-1).
    rows = [synthetic.obs("Café Republic", "Total", "Export Value", 2000, 100.0)]
    zip_path = synthetic.write_zip(tmp_path / "latin.zip", rows, encoding="latin-1")
    frame = load_domain(zip_path, "TCL")
    assert frame["area"].iloc[0] == "Café Republic"


def test_empty_data_returns_typed_empty_frame(tmp_path: Path) -> None:
    zip_path = synthetic.write_zip(tmp_path / "empty.zip", rows=[])
    frame = load_domain(zip_path, "TCL")
    assert frame.empty
    assert frame["year"].dtype == np.int64
    assert frame["value"].dtype == np.float64


def test_empty_frame_helper_has_typed_columns() -> None:
    # Directly exercise the defensive empty-result builder's contract.
    frame = load_module._empty_frame()
    assert frame.empty
    assert list(frame.columns) == ["area", "item", "element", "year", "unit", "value"]
    assert frame["year"].dtype == np.int64
    assert frame["value"].dtype == np.float64


def test_load_all_loads_each_domain(tmp_path: Path) -> None:
    tcl = synthetic.write_zip(tmp_path / "tcl.zip", _valid_rows())
    qi_rows = [
        synthetic.obs(
            "Atlantis", "Agriculture", "Gross Production Index Number", 2000, 105.0, unit="index"
        )
    ]
    qi = synthetic.write_zip(tmp_path / "qi.zip", qi_rows)

    def artifact(code: str, path: Path) -> DomainArtifact:
        return DomainArtifact(
            code=code,
            name=code,
            url=f"https://example.org/{code}.zip",
            path=path,
            sha256="0" * 64,
            size_bytes=path.stat().st_size,
            fetched_at="2026-07-15",
        )

    frames = load_all(
        {"TCL": artifact("TCL", tcl), "QI": artifact("QI", qi)},
        elements={"TCL": {"Export Value"}},
    )
    assert set(frames) == {"TCL", "QI"}
    assert set(frames["TCL"]["element"].unique()) == {"Export Value"}
    assert len(frames["QI"]) == 1
