"""Read FAOSTAT "All Data (Normalized)" CSVs out of the cached ZIPs, validated.

The bulk files are large (the trade file is ~17 million rows), so validation is
vectorized in pandas rather than done per-row through pydantic — see
``docs/DECISIONS.md`` (2026-07-15). The rules are strict and fail loud: a missing
required column, a blank Area/Item/Element, a non-integer Year, or a non-numeric Value
raises :class:`SchemaValidationError` naming the offending file row. A *blank* Value is
allowed — it means "no data" and is carried through as NaN for the panel stage to
exclude and count (never imputed here).

:class:`FaostatRow` documents the canonical schema as a typed contract; the loader emits
a DataFrame with those columns (lower-cased), integer ``year`` and float ``value``.
"""

from __future__ import annotations

import zipfile
from collections.abc import Collection, Iterator
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from cropcast.exceptions import SchemaValidationError
from cropcast.fetch import DomainArtifact

# FAOSTAT normalized columns we require, mapped to our canonical lower-case names.
_REQUIRED_COLUMNS: dict[str, str] = {
    "Area": "area",
    "Item": "item",
    "Element": "element",
    "Year": "year",
    "Unit": "unit",
    "Value": "value",
}
# Useful-if-present columns. Codes are more stable than names for selection; the flag
# explains provenance (e.g. estimated vs official) but we don't gate on it.
_OPTIONAL_COLUMNS: dict[str, str] = {
    "Area Code": "area_code",
    "Item Code": "item_code",
    "Element Code": "element_code",
    "Flag": "flag",
}
_TEXT_KEYS = ("area", "item", "element")  # must be non-empty on every row
_CANONICAL_ORDER = ("area", "item", "element", "year", "unit", "value")

_CHUNK_ROWS = 500_000
_ENCODINGS = ("utf-8-sig", "latin-1")  # sniff order; latin-1 never fails to decode


class FaostatRow(BaseModel):
    """Canonical schema for one normalized FAOSTAT observation.

    This is the documented contract the loaded DataFrame conforms to. ``value`` is
    optional because a blank cell legitimately means "no data".
    """

    model_config = ConfigDict(frozen=True)

    area: str = Field(min_length=1)
    item: str = Field(min_length=1)
    element: str = Field(min_length=1)
    year: int
    unit: str
    value: float | None
    area_code: str | None = None
    item_code: str | None = None
    element_code: str | None = None
    flag: str | None = None


def load_domain(
    source: DomainArtifact | Path | str,
    code: str,
    *,
    elements: Collection[str] | None = None,
) -> pd.DataFrame:
    """Load and validate one domain's normalized CSV into a typed DataFrame.

    ``source`` may be a fetched :class:`DomainArtifact` or a path to a ZIP. ``elements``,
    if given, keeps only rows whose Element is in that set (applied *after* validation, so
    a malformed row anywhere still fails the run) — this is what lets callers pull, say,
    only "Export Value" out of the 17M-row trade file without loading it all.
    """
    path = source.path if isinstance(source, DomainArtifact) else Path(source)
    with zipfile.ZipFile(path) as archive:
        member = _pick_csv_member(archive, code)
        encoding = _detect_encoding(archive, member)
        usecols, rename = _resolve_columns(archive, member, encoding, code)

        wanted = set(elements) if elements is not None else None
        frames: list[pd.DataFrame] = []
        row_offset = 0
        for raw_chunk in _read_chunks(archive, member, encoding, usecols):
            chunk = raw_chunk.rename(columns=rename)
            validated = _validate_chunk(chunk, code, row_offset)
            if wanted is not None:
                validated = validated[validated["element"].isin(wanted)]
            frames.append(validated)
            row_offset += len(raw_chunk)

    if not frames:  # pragma: no cover - pandas yields >=1 (possibly empty) chunk in practice
        return _empty_frame()
    return _compress(pd.concat(frames, ignore_index=True))


def load_all(
    artifacts: dict[str, DomainArtifact],
    *,
    elements: dict[str, Collection[str]] | None = None,
) -> dict[str, pd.DataFrame]:
    """Load every fetched domain. ``elements`` optionally maps a code to its element filter."""
    element_map = elements or {}
    return {
        code: load_domain(artifact, code, elements=element_map.get(code))
        for code, artifact in artifacts.items()
    }


# --- CSV member selection and encoding ------------------------------------------------


def _pick_csv_member(archive: zipfile.ZipFile, code: str) -> str:
    """Choose the normalized data CSV inside the ZIP."""
    csvs = [n for n in archive.namelist() if n.lower().endswith(".csv")]
    if not csvs:
        raise SchemaValidationError(f"{code}: ZIP contains no .csv member ({archive.filename})")
    normalized = [n for n in csvs if "normalized" in n.lower()]
    if len(normalized) == 1:
        return normalized[0]
    if len(csvs) == 1:
        return csvs[0]
    raise SchemaValidationError(
        f"{code}: cannot pick a single data CSV among {csvs!r}; expected one '(Normalized)' file"
    )


def _detect_encoding(archive: zipfile.ZipFile, member: str) -> str:
    """Return the first encoding that decodes a sample of the member cleanly."""
    with archive.open(member) as handle:
        sample = handle.read(65536)
    for encoding in _ENCODINGS:
        try:
            sample.decode(encoding)
        except UnicodeDecodeError:
            continue
        return encoding
    return "latin-1"  # pragma: no cover - unreachable: latin-1 decodes any byte string


# --- column resolution and chunked reading --------------------------------------------


def _resolve_columns(
    archive: zipfile.ZipFile, member: str, encoding: str, code: str
) -> tuple[list[str], dict[str, str]]:
    """Verify required columns exist; return (columns-to-read, original->canonical rename)."""
    with archive.open(member) as handle:
        header = pd.read_csv(handle, nrows=0, encoding=encoding)
    present = set(header.columns)
    missing = [c for c in _REQUIRED_COLUMNS if c not in present]
    if missing:
        raise SchemaValidationError(
            f"{code}: missing required column(s) {missing} in {member} (found {sorted(present)})"
        )
    rename = dict(_REQUIRED_COLUMNS)
    usecols = list(_REQUIRED_COLUMNS)
    for original, canonical in _OPTIONAL_COLUMNS.items():
        if original in present:
            usecols.append(original)
            rename[original] = canonical
    return usecols, rename


def _read_chunks(
    archive: zipfile.ZipFile, member: str, encoding: str, usecols: list[str]
) -> Iterator[pd.DataFrame]:
    """Yield the CSV in chunks, everything as raw strings (we parse/validate ourselves).

    ``na_filter=False`` keeps blank cells as empty strings rather than NaN, so we can tell
    a genuinely blank Value (allowed) apart from a non-numeric one (a schema error).
    """
    with archive.open(member) as handle:
        reader = pd.read_csv(
            handle,
            usecols=usecols,
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            encoding=encoding,
            chunksize=_CHUNK_ROWS,
        )
        # Stay inside the `with` while iterating so the member stream stays open.
        yield from reader


# --- validation -----------------------------------------------------------------------


def _validate_chunk(chunk: pd.DataFrame, code: str, row_offset: int) -> pd.DataFrame:
    """Validate one chunk and return it with typed columns. Raises naming the bad row."""
    out = pd.DataFrame(index=chunk.index)

    for key in _TEXT_KEYS:
        stripped = chunk[key].astype("string").str.strip()
        blank = stripped.eq("") | stripped.isna()
        if bool(blank.any()):
            _raise_bad_row(code, chunk, row_offset, blank, f"blank {key}")
        out[key] = stripped.astype("object")

    # Assign in canonical order (area, item, element, year, unit, value) so the frame's
    # column order is stable and predictable.
    out["year"] = _parse_year(chunk["year"], code, chunk, row_offset)
    out["unit"] = chunk["unit"].astype("string").str.strip().fillna("").astype("object")
    out["value"] = _parse_value(chunk["value"], code, chunk, row_offset)

    for canonical in _OPTIONAL_COLUMNS.values():
        if canonical in chunk.columns:
            out[canonical] = chunk[canonical].astype("object")
    return out


def _parse_year(series: pd.Series, code: str, chunk: pd.DataFrame, row_offset: int) -> pd.Series:
    stripped = series.astype("string").str.strip()
    numeric = pd.to_numeric(stripped, errors="coerce")
    bad = numeric.isna() | (numeric != numeric.round())
    if bool(bad.any()):
        _raise_bad_row(code, chunk, row_offset, bad, "non-integer Year")
    return numeric.astype("int64")


def _parse_value(series: pd.Series, code: str, chunk: pd.DataFrame, row_offset: int) -> pd.Series:
    stripped = series.astype("string").str.strip()
    is_blank = stripped.eq("") | stripped.isna()
    numeric = pd.to_numeric(stripped.where(~is_blank), errors="coerce")
    # A cell that is non-blank yet fails to parse is a real schema violation.
    bad = (~is_blank) & numeric.isna()
    if bool(bad.any()):
        _raise_bad_row(code, chunk, row_offset, bad, "non-numeric Value")
    return numeric.astype("float64")


def _raise_bad_row(
    code: str, chunk: pd.DataFrame, row_offset: int, mask: pd.Series, reason: str
) -> None:
    local = int(mask.fillna(value=False).to_numpy(dtype=bool).argmax())
    file_row = row_offset + local
    contents = chunk.iloc[local].to_dict()
    raise SchemaValidationError(
        f"{code}: {reason} at data row {file_row} (0-based, excluding header): {contents!r}"
    )


# --- output shaping -------------------------------------------------------------------


def _compress(frame: pd.DataFrame) -> pd.DataFrame:
    """Category-encode the low-cardinality text columns to shrink memory after concat."""
    for key in ("area", "item", "element", "unit"):
        frame[key] = frame[key].astype("category")
    return frame


def _empty_frame() -> pd.DataFrame:
    columns = list(_CANONICAL_ORDER)
    frame = pd.DataFrame({c: pd.Series(dtype="object") for c in columns})
    frame["year"] = frame["year"].astype("int64")
    frame["value"] = frame["value"].astype("float64")
    return frame
