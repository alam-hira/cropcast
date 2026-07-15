"""Fetch tests — fully offline. The network is monkeypatched to local bytes.

Two seams are exercised: the high-level `fetch_domain` flow (caching, verification,
provenance) with `_stream_to_file` replaced by a local copy, and the `_stream_to_file`
seam itself with `requests.get` replaced by a fake response.
"""

from __future__ import annotations

import hashlib
import zipfile
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
import requests

from cropcast import fetch
from cropcast.config import DomainSpec, Settings
from cropcast.exceptions import DataFetchError


def _make_zip_bytes(
    name: str = "data.csv", content: bytes = b"Area,Year,Value\nX,2000,1\n"
) -> bytes:
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def domain() -> DomainSpec:
    return DomainSpec(
        code="TCL",
        name="Trade: Crops and livestock products",
        bulk_url="https://example.org/Trade_CropsLivestock_E_All_Data_(Normalized).zip",
        role="target",
    )


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(cache_dir=tmp_path / "cache")


def _patch_stream(monkeypatch: pytest.MonkeyPatch, payload: bytes, calls: list[str]) -> None:
    def fake_stream(url: str, dest: Path, **_: Any) -> None:
        calls.append(url)
        dest.write_bytes(payload)

    monkeypatch.setattr(fetch, "_stream_to_file", fake_stream)


def test_fetch_downloads_verifies_and_records(
    monkeypatch: pytest.MonkeyPatch, domain: DomainSpec, settings: Settings
) -> None:
    payload = _make_zip_bytes()
    _patch_stream(monkeypatch, payload, calls=[])

    artifact = fetch.fetch_domain(domain, settings)

    assert artifact.path.exists()
    assert artifact.code == "TCL"
    assert artifact.size_bytes == len(payload)
    assert artifact.sha256 == hashlib.sha256(payload).hexdigest()
    assert artifact.path.name == "Trade_CropsLivestock_E_All_Data_(Normalized).zip"
    # Provenance sidecar round-trips to the same record.
    reloaded = fetch._load_meta(fetch._meta_path(artifact.path))
    assert reloaded == artifact


def test_cache_hit_skips_redownload_but_force_refetches(
    monkeypatch: pytest.MonkeyPatch, domain: DomainSpec, settings: Settings
) -> None:
    calls: list[str] = []
    _patch_stream(monkeypatch, _make_zip_bytes(), calls)

    fetch.fetch_domain(domain, settings)
    assert len(calls) == 1
    fetch.fetch_domain(domain, settings)  # cached: no new download
    assert len(calls) == 1
    fetch.fetch_domain(domain, settings, force=True)  # forced: re-downloads
    assert len(calls) == 2


def test_stale_cache_triggers_redownload(
    monkeypatch: pytest.MonkeyPatch, domain: DomainSpec, settings: Settings
) -> None:
    calls: list[str] = []
    _patch_stream(monkeypatch, _make_zip_bytes(), calls)
    artifact = fetch.fetch_domain(domain, settings)
    assert len(calls) == 1
    # Corrupt the cached file so its size no longer matches the recorded size: the next
    # fetch must not trust the stale cache.
    with artifact.path.open("ab") as handle:
        handle.write(b"tampered")
    fetch.fetch_domain(domain, settings)
    assert len(calls) == 2


def test_corrupt_download_raises_and_leaves_no_file(
    monkeypatch: pytest.MonkeyPatch, domain: DomainSpec, settings: Settings
) -> None:
    _patch_stream(monkeypatch, b"this is not a zip", calls=[])
    with pytest.raises(DataFetchError, match="not a valid ZIP"):
        fetch.fetch_domain(domain, settings)
    dest = settings.cache_dir / fetch._filename_for(domain.bulk_url)
    assert not dest.exists()  # nothing half-written left behind
    assert not dest.with_name(dest.name + ".part").exists()


def test_empty_download_raises(
    monkeypatch: pytest.MonkeyPatch, domain: DomainSpec, settings: Settings
) -> None:
    _patch_stream(monkeypatch, b"", calls=[])
    with pytest.raises(DataFetchError, match="empty download"):
        fetch.fetch_domain(domain, settings)


def test_checksum_mismatch_raises(
    monkeypatch: pytest.MonkeyPatch, domain: DomainSpec, settings: Settings
) -> None:
    _patch_stream(monkeypatch, _make_zip_bytes(), calls=[])
    with pytest.raises(DataFetchError, match="checksum mismatch"):
        fetch.fetch_domain(domain, settings, expected_sha256="0" * 64)


def test_http_error_is_wrapped(
    monkeypatch: pytest.MonkeyPatch, domain: DomainSpec, settings: Settings
) -> None:
    def boom(url: str, dest: Path, **_: Any) -> None:
        raise requests.HTTPError("503 Service Unavailable")

    monkeypatch.setattr(fetch, "_stream_to_file", boom)
    with pytest.raises(DataFetchError, match="download failed"):
        fetch.fetch_domain(domain, settings)


def test_fetch_all_covers_every_domain(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    _patch_stream(monkeypatch, _make_zip_bytes(), calls=[])
    artifacts = fetch.fetch_all(settings)
    assert set(artifacts) == {"TCL", "QI", "RP"}
    assert all(a.path.exists() for a in artifacts.values())


# --- the network seam itself, with requests.get faked ---------------------------------


class _FakeResponse:
    def __init__(self, chunks: Sequence[bytes], raise_exc: Exception | None = None) -> None:
        self._chunks = chunks
        self._raise_exc = raise_exc

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *_: object) -> bool:
        return False

    def raise_for_status(self) -> None:
        if self._raise_exc is not None:
            raise self._raise_exc

    def iter_content(self, chunk_size: int) -> Iterator[bytes]:  # noqa: ARG002
        yield from self._chunks


def test_stream_to_file_writes_all_chunks(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    chunks = [b"abc", b"", b"def"]  # the empty keep-alive chunk must be skipped
    monkeypatch.setattr(requests, "get", lambda *a, **k: _FakeResponse(chunks))
    dest = tmp_path / "out.zip"
    fetch._stream_to_file("https://example.org/x.zip", dest)
    assert dest.read_bytes() == b"abcdef"


def test_stream_to_file_raises_on_http_status(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    err = requests.HTTPError("404")
    monkeypatch.setattr(requests, "get", lambda *a, **k: _FakeResponse([], raise_exc=err))
    with pytest.raises(requests.HTTPError):
        fetch._stream_to_file("https://example.org/x.zip", tmp_path / "out.zip")
