# Decisions log

Autonomous judgement calls made during the build, newest first. Each entry records
the decision, its rationale, and where it lives in the code so it can be defended or
revisited. The build plan (`docs/BUILD_PLAN.md`) remains the source of truth; this log
only covers choices the plan left open.

---

## 2026-07-15 — Cross-platform task runner instead of a Makefile-only gate

**Context.** The plan names `make check` as the single quality gate and uses `uv` in
CI. On the Windows development machine neither `make` nor `uv` is installed, and the
plan explicitly anticipates this ("if Make is awkward on Hira's machine, the same
commands are documented verbatim in README").

**Decision.** Put the gate's command sequences in a dependency-free stdlib script,
`tasks.py`, invoked as `python tasks.py check`. The `Makefile` targets delegate to it
one-for-one, so `make check` (CI/Linux) and `python tasks.py check` (Windows) run the
identical commands. This keeps a single source of truth and avoids drift between a
Makefile and separately-documented Windows commands.

**Why not alternatives.** Duplicating commands in a Makefile *and* in README risks the
two drifting as the gate evolves over 12 build steps. Requiring Hira to install make on
Windows adds tooling for no benefit. A PowerShell-only script would not run in Linux CI.

**Where.** `tasks.py`, `Makefile`, README "Setup and the quality gate" section.

---

## 2026-07-15 — Target Python 3.11 though the dev machine runs 3.14

**Context.** The plan requires Python ≥ 3.11 and pins CI to 3.12. The local interpreter
is 3.14.

**Decision.** Set `requires-python = ">=3.11"` and `target-version = "py311"` for ruff /
`python_version = "3.11"` for mypy, so lint and type rules assume the lowest supported
version (the safe, conservative choice) while the code still runs on 3.12 (CI) and 3.14
(local). No 3.11-incompatible syntax is used.

**Where.** `pyproject.toml` (`[project]`, `[tool.ruff]`, `[tool.mypy]`).
