# CropCast

*An evaluation-first rebuild of a 2024 MSc coursework project that forecast national
agricultural export values with a neural network — and scored R² = −0.30 because it
couldn't measure itself honestly. CropCast redoes the same task with leakage-free
temporal validation, naïve baselines, and scale-aware metrics, and reports honestly
on when machine learning beats "copy the old value."*

> **Status: under construction.** This repository is being built step by step against
> [`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md), which is the source of truth. Results,
> the postmortem, and the full method write-up land in the final steps. Numbers in this
> README will all come from the generated report — nothing is hand-typed.

## What it does (target)

- Fetches FAOSTAT bulk data (CC BY 4.0) at runtime and caches it locally — no data is
  committed to the repo.
- Builds a country-year panel of agricultural **export value**, works in **log-growth
  space** so large and small economies count equally, and constructs leakage-free
  training/evaluation pairs at horizons *h* ∈ {1, 2, 3}.
- Backtests with **rolling-origin** evaluation and scores every model against **naïve
  baselines** (persistence, drift) using a per-country MASE-style relative MAE.
- Reports median relative MAE, win rate, per-target-year breakdowns, and an exact
  reconciliation line (pairs constructed = pairs evaluated + counted exclusions).

## Requirements

- Python ≥ 3.11
- No API keys; the only network access is the one-time FAOSTAT bulk download during
  `cropcast fetch` (the test suite and CI are fully offline).

## Setup and the quality gate

`make` is not required. The project ships a small cross-platform task runner, so the
same commands work on Windows, macOS, and Linux.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):   .venv\Scripts\Activate.ps1
# macOS/Linux (bash):     source .venv/bin/activate

# 2. Install the package with dev tooling
pip install -e ".[dev]"

# 3. Run the full quality gate (lint + format check + type check + tests+coverage)
python tasks.py check
```

If you have GNU `make` (CI does), `make check` runs the identical gate. Individual
steps are also available: `python tasks.py lint | format | typecheck | test`.

## Reproduce the results (once complete)

```bash
cropcast fetch     # download + cache FAOSTAT bulk data (network, one-time)
cropcast run       # build panel, backtest, score
cropcast report    # write reports/results.md + charts
```

## Licence and attribution

Code is MIT (see [`LICENSE`](LICENSE)). Data is FAOSTAT under CC BY 4.0; attribution
follows FAO's mandated citation format and is recorded in
[`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) and [`NOTICE`](NOTICE).
