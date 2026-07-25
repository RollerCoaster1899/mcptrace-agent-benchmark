.PHONY: install test lint format format-check type-check security coverage smoke reproduce quality clean clean-generated

install:
	uv sync --frozen --extra dev

test:
	uv run python -m pytest

lint:
	uv run ruff check src tests scripts

format:
	uv run ruff format src tests scripts

format-check:
	uv run ruff format --check src tests scripts

type-check:
	uv run mypy src tests scripts

security:
	uv run bandit -r src -c pyproject.toml
	uv export --frozen --no-dev --no-emit-project --format requirements-txt | uv run pip-audit --strict --disable-pip --require-hashes -r /dev/stdin

coverage:
	uv run python -m pytest --cov=src --cov-branch --cov-report=term-missing --cov-report=html --cov-fail-under=80

smoke:
	uv run python scripts/reproduce.py --smoke

reproduce:
	uv run python scripts/reproduce.py

quality: lint format-check type-check test coverage security

clean:
	rm -rf .coverage htmlcov .mypy_cache .ruff_cache __pycache__
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

# Clean generated artifacts (smoke, traces) but NOT tracked full benchmark evidence
clean-generated:
	rm -rf reports/smoke reports/traces
