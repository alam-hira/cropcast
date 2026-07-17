"""Named exceptions for CropCast.

Every deliberate failure in the pipeline raises one of these rather than returning a
sentinel value or silently continuing. The project's rule is "fail loud, never
fabricate," and named exceptions are how that rule is enforced in code: a crash points
straight at its cause. Each class documents exactly when it is raised.

All inherit from :class:`CropCastError`, so a caller can catch the whole family with a
single ``except CropCastError`` while still being able to distinguish specific causes.
"""

from __future__ import annotations


class CropCastError(Exception):
    """Base class for every error CropCast raises on purpose."""


class ConfigError(CropCastError):
    """Configuration is inconsistent in a way not expressible as pydantic validation.

    Field-level and simple cross-field checks live on the pydantic model in
    ``config.py`` and raise :class:`pydantic.ValidationError`. This class is reserved
    for higher-level invariants enforced outside the model.
    """


class DataFetchError(CropCastError):
    """A bulk download failed, was truncated, or failed its integrity check.

    Raised by ``fetch.py``. Not raised for a merely slow download — only for a result
    that cannot be trusted: an HTTP error, a size or SHA-256 mismatch, or a corrupt ZIP.
    """


class SchemaValidationError(CropCastError):
    """A fetched CSV row does not match the expected FAOSTAT normalized schema.

    Raised by ``load.py``. The message names the offending row so the problem can be
    located in the source file without guesswork.
    """


class AggregateItemNotFoundError(CropCastError):
    """TCL has no total-agriculture aggregate item for the Export Value element.

    Raised during load/panel construction. This is a hard stop by design: the build
    plan forbids summing per-item rows as a substitute (their units are incompatible —
    it was a real failure of the 2024 project). If this fires, a human must decide how
    to proceed rather than the pipeline improvising.
    """


class CompletenessError(CropCastError):
    """The completeness gate left too few countries to evaluate meaningfully.

    Raised by ``panel.py`` when, after excluding countries with fewer than the required
    number of valid export-value years, nothing usable remains. Individual excluded
    countries are *counted and reported*, never raised — this fires only for a wholesale
    failure such as an empty or wrong snapshot.
    """


class DenyListInvariantError(CropCastError):
    """FAOSTAT's area structure no longer matches what the non-country deny-list assumes.

    Raised by ``panel.py`` on the real fetch path when either (a) a denied Area Code has
    left the snapshot, or (b) the "China" (351) roll-up no longer equals the sum of its four
    reporting economies. The deny-list is a fixed list of area codes proven complete against
    one snapshot; both conditions mean FAOSTAT restructured its areas, so that proof — and
    possibly the list — no longer holds and a nested aggregate could be scoring as a country.
    The build stops rather than publish a per-country claim it can no longer support.
    """


class DegenerateEvaluationError(CropCastError):
    """Fewer rolling origins are possible than the configured minimum.

    Raised by ``evaluate.py``. With too few origins the backtest cannot yield a
    trustworthy estimate, so the run stops rather than publishing a fragile number.
    """


class ReconciliationError(CropCastError):
    """Pair accounting does not balance: constructed != evaluated + exclusions.

    Raised by ``evaluate.py``. This is the tripwire that guarantees every constructed
    pair is accounted for. If it fires, a pair was silently dropped or double-counted
    and the results cannot be trusted.
    """
