"""Smoke test for the packaged module.

At step 0 this exists so the coverage gate has something real to measure and so
CI proves the package imports cleanly in a fresh environment. It grows as modules
are added.
"""

from __future__ import annotations

import cropcast


def test_version_is_nonempty_string() -> None:
    assert isinstance(cropcast.__version__, str)
    assert cropcast.__version__
