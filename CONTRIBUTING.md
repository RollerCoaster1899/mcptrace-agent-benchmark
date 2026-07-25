# Contributing

## Code of Conduct

Be respectful, constructive, and professional.

## Getting Started

1. Fork the repository.
2. Install dependencies: `uv sync --extra dev`
3. Install pre-commit hooks: `pre-commit install`
4. Create a feature branch.

## Development Workflow

1. Write tests for new functionality.
2. Implement the feature.
3. Run all checks: `make quality`
4. Commit and push.

## Code Style

- Follow PEP 8 via ruff linting
- Use camelCase for function and variable names
- Use UPPER_CASE for constants
- Use PascalCase for classes
- Type hints are required for public interfaces
- Docstrings for public modules and functions

## Testing

- Unit tests in `tests/unit/` for isolated logic
- Integration tests in `tests/integration/` for MCP interaction
- Smoke tests for end-to-end artifact generation
- Aim for >=80% branch coverage on source code

## Pull Request Process

1. Ensure all tests pass.
2. Ensure `make quality` passes (lint, format, type-check, test, coverage).
3. Update documentation if needed.
4. The PR will be reviewed for correctness, safety, and maintainability.

## Adding Scenarios

1. Create a JSON file in `data/scenarios/`.
2. Define required fields: scenarioId, name, description, etc.
3. Add scripted steps for each method.
4. Add the scenarioId to `configs/base.yaml` benchmark list.
5. Write tests for the new scenario.

## Reporting Issues

Use GitHub issues for bug reports and feature requests.
