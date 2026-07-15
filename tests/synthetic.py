"""Deterministic synthetic FAOSTAT data for the offline test suite.

Everything here is invented — no real FAOSTAT rows are ever committed. Fixtures are
generated in code (not stored as binary ZIPs) so a reader can see exactly what they
contain and so golden values can be hand-computed from the numbers below.

`write_zip` and `obs` are the low-level builders used across the load/panel/features
tests. The canonical multi-country panel used by the pipeline tests is added alongside
the modules that consume it.
"""

from __future__ import annotations

import csv
import io
import zipfile
from collections.abc import Iterable, Mapping
from pathlib import Path

# A realistic superset of FAOSTAT's normalized header. The loader needs only Area/Item/
# Element/Year/Unit/Value (plus optional codes/flag); the rest make fixtures look real.
FULL_COLUMNS: list[str] = [
    "Area Code",
    "Area Code (M49)",
    "Area",
    "Item Code",
    "Item",
    "Element Code",
    "Element",
    "Year Code",
    "Year",
    "Unit",
    "Value",
    "Flag",
]

DEFAULT_MEMBER = "Data_E_All_Data_(Normalized).csv"


def obs(
    area: str,
    item: str,
    element: str,
    year: int,
    value: float | None,
    *,
    unit: str = "1000 US$",
    area_code: str = "1",
    item_code: str = "1",
    element_code: str = "5922",
    flag: str = "A",
) -> dict[str, str]:
    """One normalized FAOSTAT observation as a row dict. ``value=None`` -> blank cell."""
    return {
        "Area Code": area_code,
        "Area Code (M49)": "'004",
        "Area": area,
        "Item Code": item_code,
        "Item": item,
        "Element Code": element_code,
        "Element": element,
        "Year Code": str(year),
        "Year": str(year),
        "Unit": unit,
        "Value": "" if value is None else _format_value(value),
        "Flag": flag,
    }


def _format_value(value: float) -> str:
    # Integers render without a trailing ".0" so fixtures read like real FAOSTAT files.
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def write_zip(
    path: Path,
    rows: Iterable[Mapping[str, str]],
    *,
    columns: list[str] | None = None,
    member: str = DEFAULT_MEMBER,
    encoding: str = "utf-8",
) -> Path:
    """Write ``rows`` to a CSV inside a ZIP at ``path`` and return ``path``."""
    field_names = columns if columns is not None else FULL_COLUMNS
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=field_names, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in field_names})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, buffer.getvalue().encode(encoding))
    return path
