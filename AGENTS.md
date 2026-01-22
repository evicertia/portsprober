# AGENTS.md - node-exporter listen ports monitor

This document provides instructions for AI coding agents working on this repository.

## Project Overview

Python script that generates Prometheus textfile collector metrics for `node-exporter`,
indicating whether specific ports on the local node are in LISTEN state.

- **Language**: Python 3.10+
- **Output**: `.prom` file for node-exporter textfile collector
- **Metric**: `node_listen{proto="tcp",port="<port>",err="<err>"}` (0=OK, 1=ERROR)

---

## Build/Lint/Test Commands

### Install dependencies
```bash
pip install -e ".[dev]"
```

### Run all tests
```bash
pytest
pytest -v              # verbose output
pytest --tb=short      # shorter tracebacks
```

### Run a single test file
```bash
pytest tests/test_checker.py
pytest tests/test_config.py
pytest tests/test_metrics.py
pytest tests/test_integration.py
```

### Run a single test function
```bash
pytest tests/test_checker.py::TestNormalizeError::test_connection_refused
pytest tests/test_config.py::TestLoadConfig::test_valid_config
```

### Run tests matching a pattern
```bash
pytest -k "timeout"              # all tests with "timeout" in name
pytest -k "TestCheckPort"        # all tests in TestCheckPort class
```

### Run with coverage
```bash
pip install pytest-cov
pytest --cov=src --cov-report=term-missing
```

### Run the script
```bash
python -m src -c config/ports.yml              # output to stdout
python -m src -c config/ports.yml -o out.prom  # output to file
python -m src -c config/ports.yml -v           # verbose mode
python -m src -c config/ports.yml -t 2.0       # custom timeout
```

---

## Code Style Guidelines

### Imports
- Standard library imports first, then third-party, then local
- Use absolute imports from `src.` package: `from src.config import CheckConfig`
- Group imports with blank lines between groups

```python
import errno
import socket
from dataclasses import dataclass

import yaml

from .checker import CheckResult
```

### Type Annotations
- Use modern Python 3.10+ type hints: `list[str]`, `dict[str, int]`, not `List`, `Dict`
- Use `str | None` instead of `Optional[str]`
- Annotate all function parameters and return types
- Use `Any` sparingly (only for raw YAML/JSON data)

### Docstrings
- Use Google-style docstrings with Args, Returns, Raises sections
- Every module, class, and public function must have a docstring

```python
def check_port(proto: str, port: int, timeout: float) -> CheckResult:
    """Check if a port is listening on localhost.

    Args:
        proto: Protocol to check. Currently only "tcp" is supported.
        port: Port number to check (1-65535).
        timeout: Connection timeout in seconds.

    Returns:
        A CheckResult indicating whether the port is listening.
    """
```

### Naming Conventions
- Functions/variables: `snake_case` (e.g., `check_port`, `normalize_error`)
- Classes: `PascalCase` (e.g., `CheckResult`, `ConfigError`)
- Constants: `UPPER_SNAKE_CASE`
- Private functions: prefix with `_` (e.g., `_validate_check`)

### Data Classes
- Use `@dataclass(frozen=True)` for immutable data structures
- Document all attributes in the docstring

### Error Handling
- Define custom exceptions inheriting from `Exception`
- Use specific exception types, avoid bare `except:`
- Normalize errors to stable strings for Prometheus labels
- Re-raise with context using `raise ... from e`

```python
class ConfigError(Exception):
    """Raised when configuration is invalid."""
    pass

try:
    data = yaml.safe_load(content)
except yaml.YAMLError as e:
    raise ConfigError(f"Failed to parse YAML: {e}") from e
```

### Testing Conventions
- Use `pytest` with class-based test organization
- Test classes: `TestClassName` (e.g., `TestNormalizeError`, `TestCheckPort`)
- Test methods: `test_<scenario>` (e.g., `test_connection_refused`)
- Use fixtures for setup/teardown (e.g., `tmp_path`, custom `tcp_server`)
- Mock external dependencies with `unittest.mock.patch`

---

## Repository Structure

```
src/
  __init__.py
  __main__.py       # Entry point for python -m src
  main.py           # CLI argument parsing and orchestration
  checker.py        # Port checking logic (socket connections)
  config.py         # YAML config loading and validation
  metrics.py        # Prometheus metric rendering
tests/
  test_checker.py   # Unit tests for checker module
  test_config.py    # Unit tests for config validation
  test_metrics.py   # Unit tests for metric rendering
  test_integration.py # End-to-end tests with real sockets
config/
  ports.yml         # Example configuration file
```

---

## Git Workflow Rules

- **NEVER** commit directly to `master` - always use Pull Requests
- **NEVER** force-push or rebase on `master`
- Branch naming: `feature/<desc>`, `fix/<desc>`, `refactor/<desc>`
- Keep commits small, atomic, and descriptive
- All PRs must include tests for new/changed functionality

---

## Definition of Done

A change is complete when:
1. Tests pass (`pytest` exits 0)
2. README.md is updated if behavior/config/metrics change
3. Code follows the style guidelines above
4. PR is ready for human review
