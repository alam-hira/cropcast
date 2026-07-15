"""Cross-platform task runner for CropCast.

Why this file exists: `make` is not installed on the Windows development machine
and `uv` is used only in CI, yet the build plan requires that the exact same
quality gate pass in *both* environments. Rather than duplicate the command
sequences in a Makefile and again in Windows docs (which would drift apart), the
gate lives here in dependency-free standard-library Python and is invoked the
same way everywhere::

    python tasks.py check      # the full gate: lint + format-check + typecheck + tests

The Makefile targets simply delegate to this file, so `make check` (used in CI on
Linux) and `python tasks.py check` (used locally on Windows) run byte-for-byte
identical commands. One source of truth, no drift.

Every tool is invoked as ``python -m <tool>`` so it resolves from whatever
virtualenv is active, with no reliance on scripts being on PATH.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable

# The files the linter/formatter act on. Kept in one place so every target agrees.
_SOURCES = ["src", "tests", "tasks.py"]


def _run(cmd: list[str]) -> None:
    """Run a command, echoing it first; abort the whole task on the first failure."""
    print(f"$ {' '.join(cmd)}", flush=True)
    completed = subprocess.run(cmd)  # noqa: S603 - fixed, trusted argument lists
    if completed.returncode != 0:
        sys.exit(completed.returncode)


def lint() -> None:
    """Static lint checks (no changes made)."""
    _run([sys.executable, "-m", "ruff", "check", *_SOURCES])


def format_check() -> None:
    """Fail if any file is not formatted (CI mode: never rewrites files)."""
    _run([sys.executable, "-m", "ruff", "format", "--check", *_SOURCES])


def format_() -> None:
    """Auto-format and auto-fix lint issues in place (local convenience)."""
    _run([sys.executable, "-m", "ruff", "format", *_SOURCES])
    _run([sys.executable, "-m", "ruff", "check", "--fix", *_SOURCES])


def typecheck() -> None:
    """Type-check using the configuration in pyproject.toml."""
    _run([sys.executable, "-m", "mypy"])


def test() -> None:
    """Run the offline test suite with the coverage gate."""
    _run([sys.executable, "-m", "pytest"])


def check() -> None:
    """The full gate, in the order a reviewer would want failures reported."""
    lint()
    format_check()
    typecheck()
    test()


def smoke() -> None:
    """Real end-to-end run against live FAOSTAT (dev machine only; touches network).

    Wired to the CLI in build step 10. Never run in CI or by `check`.
    """
    _run([sys.executable, "-m", "cropcast", "fetch"])
    _run([sys.executable, "-m", "cropcast", "run"])
    _run([sys.executable, "-m", "cropcast", "report"])


def report() -> None:
    """Regenerate reports/results.md from cached data (dev machine only)."""
    _run([sys.executable, "-m", "cropcast", "report"])


# Public task name -> function. "format" and "format-check" use hyphens on the CLI.
_TASKS: dict[str, Callable[[], None]] = {
    "lint": lint,
    "format": format_,
    "format-check": format_check,
    "typecheck": typecheck,
    "test": test,
    "check": check,
    "smoke": smoke,
    "report": report,
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("task", choices=sorted(_TASKS), help="task to run")
    args = parser.parse_args()
    _TASKS[args.task]()


if __name__ == "__main__":
    main()
