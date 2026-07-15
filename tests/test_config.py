"""Config defaults, env round-trip, and fail-loud validation."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from cropcast.config import DEFAULT_DOMAINS, DomainSpec, Settings


def test_defaults_match_the_spec() -> None:
    s = Settings()
    assert s.horizons == (1, 2, 3)
    assert s.min_valid_years == 12
    assert s.n_origins == 5
    assert s.min_origins == 3
    assert s.random_state == 0
    assert s.year_min is None and s.year_max is None
    assert {d.code for d in s.domains} == {"TCL", "QI", "RP"}


def test_exactly_one_target_domain() -> None:
    s = Settings()
    assert s.target_domain.code == "TCL"
    assert {d.code for d in s.covariate_domains} == {"QI", "RP"}
    assert s.domain("QI").role == "covariate"
    with pytest.raises(KeyError):
        s.domain("NOPE")


def test_from_env_with_no_vars_equals_defaults() -> None:
    # Round-trip: an empty environment reproduces the plain defaults exactly.
    assert Settings.from_env({}) == Settings()


def test_from_env_applies_overrides() -> None:
    s = Settings.from_env(
        {
            "CROPCAST_MIN_VALID_YEARS": "20",
            "CROPCAST_HORIZONS": "1, 3",
            "CROPCAST_CACHE_DIR": "/tmp/cropcast-test",
            "CROPCAST_RANDOM_STATE": "7",
            "CROPCAST_UNKNOWN": "ignored",  # unknown CROPCAST_* vars are ignored
        }
    )
    assert s.min_valid_years == 20
    assert s.horizons == (1, 3)
    assert s.cache_dir == Path("/tmp/cropcast-test")
    assert s.random_state == 7


def test_model_dump_validate_round_trip() -> None:
    original = Settings.from_env({"CROPCAST_YEAR_MIN": "2000", "CROPCAST_YEAR_MAX": "2020"})
    assert Settings.model_validate(original.model_dump()) == original


def test_cache_dir_expands_user() -> None:
    s = Settings.from_env({"CROPCAST_CACHE_DIR": "~/somewhere"})
    assert "~" not in str(s.cache_dir)
    assert s.cache_dir == Path.home() / "somewhere"


def test_horizons_are_sorted_and_deduplicated_only_when_valid() -> None:
    assert Settings(horizons=(3, 1, 2)).horizons == (1, 2, 3)


@pytest.mark.parametrize(
    "env",
    [
        {"CROPCAST_HORIZONS": "0"},  # horizon < 1
        {"CROPCAST_HORIZONS": "1,1"},  # duplicate horizon
        {"CROPCAST_HORIZONS": ""},  # empty horizon set
        {"CROPCAST_HORIZONS": "abc"},  # non-integer horizon
        {"CROPCAST_MIN_VALID_YEARS": "2"},  # below the ge=4 floor
        {"CROPCAST_N_ORIGINS": "2", "CROPCAST_MIN_ORIGINS": "3"},  # n_origins < min_origins
        {"CROPCAST_YEAR_MIN": "2020", "CROPCAST_YEAR_MAX": "2000"},  # min > max
    ],
)
def test_invalid_config_raises(env: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Settings.from_env(env)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"code": "tcl"},  # lower-case code
        {"bulk_url": "http://example.org/x.zip"},  # not https
        {"bulk_url": "https://example.org/x.csv"},  # not a zip
    ],
)
def test_domain_spec_rejects_bad_values(kwargs: dict[str, str]) -> None:
    base = {
        "code": "TCL",
        "name": "Trade",
        "bulk_url": "https://example.org/x.zip",
        "role": "target",
    }
    with pytest.raises(ValidationError):
        DomainSpec(**{**base, **kwargs})


def test_duplicate_domain_codes_rejected() -> None:
    dup = DEFAULT_DOMAINS + (DEFAULT_DOMAINS[0],)
    with pytest.raises(ValidationError):
        Settings(domains=dup)


def test_requires_exactly_one_target() -> None:
    two_covariates = tuple(
        DomainSpec(code=d.code, name=d.name, bulk_url=d.bulk_url, role="covariate")
        for d in DEFAULT_DOMAINS
    )
    with pytest.raises(ValidationError):
        Settings(domains=two_covariates)


def test_settings_is_frozen() -> None:
    s = Settings()
    with pytest.raises(ValidationError):
        s.min_valid_years = 99  # type: ignore[misc]
