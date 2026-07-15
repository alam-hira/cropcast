"""Download FAOSTAT bulk ZIPs into a local cache and record their provenance.

This is the only module that touches the network, and it does so only when actually
run (``cropcast fetch`` / ``make smoke``) — never during tests or CI. The public entry
points are :func:`fetch_domain` and :func:`fetch_all`.

Design notes for the reader:

* **Fail loud.** A download that cannot be trusted (HTTP error, empty file, not a real
  ZIP, or a checksum mismatch) raises :class:`DataFetchError`. We never leave a
  half-written or corrupt file where a later step could mistake it for good data: the
  download goes to a ``.part`` temp file and is only moved into place once verified.
* **Cache, don't re-fetch.** The TCL trade file is ~265 MB. Once downloaded and recorded,
  a later run trusts the cached copy (matched by recorded size) instead of downloading
  again. Pass ``force=True`` to override.
* **Provenance.** Alongside each ZIP we write a ``*.meta.json`` sidecar with the URL,
  SHA-256, size, and access date — the machine-readable form of ``docs/DATA_SOURCES.md``.
"""

from __future__ import annotations

import hashlib
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests
from pydantic import BaseModel, ConfigDict

from cropcast.config import DomainSpec, Settings
from cropcast.exceptions import DataFetchError

# Connect timeout is short (a dead host should fail fast); read timeout is generous
# because the trade file is large and served slowly.
_HTTP_TIMEOUT: tuple[int, int] = (10, 300)
_CHUNK_BYTES = 1 << 20  # 1 MiB streaming chunks — bounded memory for a 265 MB file.


class DomainArtifact(BaseModel):
    """A fetched-and-verified domain file plus its provenance record."""

    model_config = ConfigDict(frozen=True)

    code: str
    name: str
    url: str
    path: Path
    sha256: str
    size_bytes: int
    fetched_at: str  # ISO date (UTC) the file was downloaded/verified


def fetch_domain(
    domain: DomainSpec,
    settings: Settings,
    *,
    force: bool = False,
    expected_sha256: str | None = None,
) -> DomainArtifact:
    """Fetch one domain's bulk ZIP into the cache, verify it, and record provenance.

    Returns the cached artifact untouched when a valid copy already exists (unless
    ``force``). ``expected_sha256``, if given, pins the download and makes any mismatch a
    hard failure — used by ``make smoke`` to detect a changed remote file.
    """
    cache_dir = settings.cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / _filename_for(domain.bulk_url)
    meta_path = _meta_path(dest)

    if not force and dest.exists() and meta_path.exists():
        cached = _load_meta(meta_path)
        # Fast path: trust the cache when the recorded size matches the file on disk.
        # (Re-hashing 265 MB on every run would be wasteful; `force=True` re-verifies.)
        if cached.path == dest and dest.stat().st_size == cached.size_bytes:
            return cached

    tmp = dest.with_name(dest.name + ".part")
    try:
        _stream_to_file(domain.bulk_url, tmp)
    except requests.RequestException as exc:
        tmp.unlink(missing_ok=True)
        raise DataFetchError(
            f"download failed for {domain.code} from {domain.bulk_url}: {exc}"
        ) from exc

    try:
        _validate_zip(tmp, domain)
        sha256 = _sha256_of(tmp)
        if expected_sha256 is not None and sha256 != expected_sha256:
            raise DataFetchError(
                f"checksum mismatch for {domain.code}: expected {expected_sha256}, got {sha256}"
            )
        size_bytes = tmp.stat().st_size
    except DataFetchError:
        tmp.unlink(missing_ok=True)
        raise

    tmp.replace(dest)  # atomic move: `dest` never exists in a half-written state.
    artifact = DomainArtifact(
        code=domain.code,
        name=domain.name,
        url=domain.bulk_url,
        path=dest,
        sha256=sha256,
        size_bytes=size_bytes,
        fetched_at=_today(),
    )
    _write_meta(meta_path, artifact)
    return artifact


def fetch_all(settings: Settings, *, force: bool = False) -> dict[str, DomainArtifact]:
    """Fetch every configured domain; returns a mapping of domain code to artifact."""
    return {d.code: fetch_domain(d, settings, force=force) for d in settings.domains}


def cached_artifacts(settings: Settings) -> dict[str, DomainArtifact]:
    """Return the already-cached artifacts without touching the network (offline).

    Raises :class:`DataFetchError` naming the first domain that has not been fetched yet,
    so ``cropcast run`` fails loudly with "run fetch first" rather than downloading.
    """
    out: dict[str, DomainArtifact] = {}
    for domain in settings.domains:
        dest = settings.cache_dir / _filename_for(domain.bulk_url)
        meta = _meta_path(dest)
        if not (dest.exists() and meta.exists()):
            raise DataFetchError(
                f"{domain.code} is not cached at {dest}; run `cropcast fetch` first"
            )
        out[domain.code] = _load_meta(meta)
    return out


# --- internal seams (module-level so tests can monkeypatch the network away) ---------


def _stream_to_file(
    url: str,
    dest: Path,
    *,
    timeout: tuple[int, int] = _HTTP_TIMEOUT,
    chunk_bytes: int = _CHUNK_BYTES,
) -> None:
    """Stream an HTTP GET straight to disk. The one and only network call in CropCast."""
    with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with dest.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=chunk_bytes):
                if chunk:  # filter out keep-alive empty chunks
                    handle.write(chunk)


def _validate_zip(path: Path, domain: DomainSpec) -> None:
    """Raise DataFetchError unless `path` is a non-empty, structurally valid ZIP."""
    if path.stat().st_size == 0:
        raise DataFetchError(f"empty download for {domain.code} ({domain.bulk_url})")
    if not zipfile.is_zipfile(path):
        raise DataFetchError(f"download for {domain.code} is not a valid ZIP file: {path.name}")


def _sha256_of(path: Path, *, chunk_bytes: int = _CHUNK_BYTES) -> str:
    """Streaming SHA-256 so we never load a multi-hundred-MB file into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_bytes), b""):
            digest.update(block)
    return digest.hexdigest()


def _filename_for(url: str) -> str:
    """The cache filename is the URL's final path segment (e.g. Trade_..._(Normalized).zip)."""
    return unquote(urlsplit(url).path.rsplit("/", 1)[-1])


def _meta_path(dest: Path) -> Path:
    return dest.with_name(dest.name + ".meta.json")


def _write_meta(meta_path: Path, artifact: DomainArtifact) -> None:
    meta_path.write_text(artifact.model_dump_json(indent=2), encoding="utf-8")


def _load_meta(meta_path: Path) -> DomainArtifact:
    return DomainArtifact.model_validate_json(meta_path.read_text(encoding="utf-8"))


def _today() -> str:
    return datetime.now(UTC).date().isoformat()
