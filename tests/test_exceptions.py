"""All named exceptions exist, share a base, and carry their message."""

from __future__ import annotations

import pytest

from cropcast.exceptions import (
    AggregateItemNotFoundError,
    CompletenessError,
    ConfigError,
    CropCastError,
    DataFetchError,
    DegenerateEvaluationError,
    ReconciliationError,
    SchemaValidationError,
)

_ALL_ERRORS = [
    ConfigError,
    DataFetchError,
    SchemaValidationError,
    AggregateItemNotFoundError,
    CompletenessError,
    DegenerateEvaluationError,
    ReconciliationError,
]


@pytest.mark.parametrize("error_cls", _ALL_ERRORS)
def test_every_error_derives_from_base(error_cls: type[CropCastError]) -> None:
    assert issubclass(error_cls, CropCastError)


@pytest.mark.parametrize("error_cls", _ALL_ERRORS)
def test_error_preserves_message(error_cls: type[CropCastError]) -> None:
    err = error_cls("boom")
    assert str(err) == "boom"
    # A single `except CropCastError` catches every family member.
    with pytest.raises(CropCastError):
        raise err
