"""Typed, validated configuration for CropCast.

Every tunable knob lives here in one immutable, validated object, so invalid settings
fail loudly at construction time instead of deep inside the pipeline. Defaults reproduce
the build plan's specification exactly. Values can be overridden from environment
variables (prefix ``CROPCAST_``) via :meth:`Settings.from_env`, which keeps a run
reproducible and free of hidden global state.

The FAOSTAT domain URLs below are the ones verified in build step 1. The authoritative
human-readable record — with file sizes, update dates, and the per-domain licence /
third-party checks — is ``docs/DATA_SOURCES.md``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_FAOSTAT_BULK = "https://bulks-faostat.fao.org/production"
_ENV_PREFIX = "CROPCAST_"


class DomainSpec(BaseModel):
    """One FAOSTAT domain to fetch: its code, human-readable name, bulk URL, and role."""

    model_config = ConfigDict(frozen=True)

    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    bulk_url: str
    role: Literal["target", "covariate"]

    @field_validator("code")
    @classmethod
    def _code_is_upper(cls, value: str) -> str:
        if not value.isupper():
            raise ValueError(f"domain code must be upper-case, got {value!r}")
        return value

    @field_validator("bulk_url")
    @classmethod
    def _url_is_https_zip(cls, value: str) -> str:
        # Keyless HTTPS to a FAOSTAT "All Data (Normalized)" ZIP, as verified in step 1.
        if not value.startswith("https://"):
            raise ValueError(f"bulk_url must use https, got {value!r}")
        if not value.endswith(".zip"):
            raise ValueError(f"bulk_url must point to a .zip, got {value!r}")
        return value


# The three verified domains (see docs/DATA_SOURCES.md). One target, two covariates.
DEFAULT_DOMAINS: tuple[DomainSpec, ...] = (
    DomainSpec(
        code="TCL",
        name="Trade: Crops and livestock products",
        bulk_url=f"{_FAOSTAT_BULK}/Trade_CropsLivestock_E_All_Data_(Normalized).zip",
        role="target",
    ),
    DomainSpec(
        code="QI",
        name="Production: Production Indices",
        bulk_url=f"{_FAOSTAT_BULK}/Production_Indices_E_All_Data_(Normalized).zip",
        role="covariate",
    ),
    DomainSpec(
        code="RP",
        name="Land, Inputs and Sustainability: Pesticides Use",
        bulk_url=f"{_FAOSTAT_BULK}/Inputs_Pesticides_Use_E_All_Data_(Normalized).zip",
        role="covariate",
    ),
)


def _default_cache_dir() -> Path:
    """Default fetch cache: ``~/.cache/cropcast`` — outside the repository by design."""
    return Path.home() / ".cache" / "cropcast"


class Settings(BaseModel):
    """Immutable, validated run configuration.

    Build with :class:`Settings` for defaults, or :meth:`from_env` to layer environment
    overrides on top. The object is frozen: once constructed it cannot change, so no code
    downstream can quietly mutate a gate threshold mid-run.
    """

    model_config = ConfigDict(frozen=True)

    #: Where fetched bulk ZIPs are cached. Never inside the repository.
    cache_dir: Path = Field(default_factory=_default_cache_dir)
    #: Domains to fetch. Exactly one must have role "target".
    domains: tuple[DomainSpec, ...] = DEFAULT_DOMAINS
    #: Forecast horizons in years; headline is the largest. Plan: {1, 2, 3}.
    horizons: tuple[int, ...] = (1, 2, 3)
    #: Completeness gate: minimum valid export-value years for a country to enter the panel.
    min_valid_years: int = Field(default=12, ge=4)
    #: Number of rolling origins requested per horizon (K in the plan).
    n_origins: int = Field(default=5, ge=1)
    #: Hard floor on achievable origins; below this the run raises DegenerateEvaluationError.
    min_origins: int = Field(default=3, ge=1)
    #: Optional clip of the panel window (inclusive). None means "use the whole snapshot".
    year_min: int | None = None
    year_max: int | None = None
    #: Seed for every model with a random component, so runs are reproducible.
    random_state: int = 0

    @field_validator("cache_dir")
    @classmethod
    def _expand_user(cls, value: Path) -> Path:
        # Resolve a leading ~ so downstream code always sees an absolute-ish path.
        return Path(value).expanduser()

    @field_validator("horizons")
    @classmethod
    def _valid_horizons(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if not value:
            raise ValueError("horizons must be non-empty")
        if any(h < 1 for h in value):
            raise ValueError(f"all horizons must be >= 1, got {value}")
        if len(set(value)) != len(value):
            raise ValueError(f"horizons must be unique, got {value}")
        return tuple(sorted(value))

    @model_validator(mode="after")
    def _check_cross_field(self) -> Self:
        if self.n_origins < self.min_origins:
            raise ValueError(
                f"n_origins ({self.n_origins}) must be >= min_origins ({self.min_origins})"
            )
        if (
            self.year_min is not None
            and self.year_max is not None
            and self.year_min > self.year_max
        ):
            raise ValueError(f"year_min ({self.year_min}) must be <= year_max ({self.year_max})")
        codes = [d.code for d in self.domains]
        if len(set(codes)) != len(codes):
            raise ValueError(f"domain codes must be unique, got {codes}")
        n_targets = sum(1 for d in self.domains if d.role == "target")
        if n_targets != 1:
            raise ValueError(f"exactly one domain must have role 'target', found {n_targets}")
        return self

    @property
    def target_domain(self) -> DomainSpec:
        """The single target domain (guaranteed to exist by validation)."""
        return next(d for d in self.domains if d.role == "target")

    @property
    def covariate_domains(self) -> tuple[DomainSpec, ...]:
        """The covariate domains, in configured order."""
        return tuple(d for d in self.domains if d.role == "covariate")

    def domain(self, code: str) -> DomainSpec:
        """Look up a domain by code, or raise KeyError."""
        for d in self.domains:
            if d.code == code:
                return d
        raise KeyError(code)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Self:
        """Build settings from ``CROPCAST_*`` environment variables over the defaults.

        Recognised variables (all optional): ``CROPCAST_CACHE_DIR``,
        ``CROPCAST_HORIZONS`` (comma-separated, e.g. ``"1,2,3"``),
        ``CROPCAST_MIN_VALID_YEARS``, ``CROPCAST_N_ORIGINS``, ``CROPCAST_MIN_ORIGINS``,
        ``CROPCAST_YEAR_MIN``, ``CROPCAST_YEAR_MAX``, ``CROPCAST_RANDOM_STATE``.

        Unknown ``CROPCAST_*`` variables are ignored. Raw strings are handed to pydantic,
        which coerces and validates them, so an invalid value raises
        :class:`pydantic.ValidationError` rather than being silently dropped.
        """
        src = os.environ if env is None else env
        overrides: dict[str, object] = {}

        scalar_fields = {
            "CACHE_DIR": "cache_dir",
            "MIN_VALID_YEARS": "min_valid_years",
            "N_ORIGINS": "n_origins",
            "MIN_ORIGINS": "min_origins",
            "YEAR_MIN": "year_min",
            "YEAR_MAX": "year_max",
            "RANDOM_STATE": "random_state",
        }
        for var, field_name in scalar_fields.items():
            raw = src.get(f"{_ENV_PREFIX}{var}")
            if raw is not None:
                overrides[field_name] = raw

        horizons = src.get(f"{_ENV_PREFIX}HORIZONS")
        if horizons is not None:
            # Split into string tokens; pydantic coerces each to int and our validator
            # rejects an empty/duplicate/non-positive set.
            overrides["horizons"] = [tok.strip() for tok in horizons.split(",") if tok.strip()]

        return cls.model_validate(overrides)
