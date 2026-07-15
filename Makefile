# CropCast task shortcuts. These simply delegate to tasks.py so the gate is
# identical here (CI, Linux) and via `python tasks.py <target>` (Windows dev).
# See tasks.py for what each target actually runs.
.PHONY: setup lint format typecheck test check smoke report

setup:
	python -m pip install -e ".[dev]"

lint:
	python tasks.py lint

format:
	python tasks.py format

typecheck:
	python tasks.py typecheck

test:
	python tasks.py test

check:
	python tasks.py check

smoke:
	python tasks.py smoke

report:
	python tasks.py report
