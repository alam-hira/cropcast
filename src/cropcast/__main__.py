"""Enable ``python -m cropcast <command>`` (used by ``make smoke``)."""

from __future__ import annotations

from cropcast.cli import main

if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
