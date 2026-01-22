# Makefile for local development
# Run 'make' or 'make help' to see available targets.

.PHONY: help venv install test test-verbose build clean run

# Virtual environment python path
VENV_PYTHON := .venv/bin/python

# Default target
help:
	@echo "Available targets:"
	@echo "  make help          Show this help message"
	@echo "  make venv          Create virtual environment in .venv/"
	@echo "  make install       Install package in editable mode with dev deps"
	@echo "  make test          Run pytest"
	@echo "  make test-verbose  Run pytest in verbose mode"
	@echo "  make build         Build Python package (dist/)"
	@echo "  make clean         Remove build artifacts, caches, and .venv/"
	@echo "  make run           Run exporter locally (output to /tmp/node_listen.prom)"

venv:
	@if [ ! -x $(VENV_PYTHON) ]; then \
		echo "Creating virtual environment in .venv/..."; \
		python3 -m venv .venv; \
	else \
		echo "Virtual environment already exists."; \
	fi

install: venv
	$(VENV_PYTHON) -m pip install --upgrade pip
	$(VENV_PYTHON) -m pip install -e ".[dev]"

test: install
	$(VENV_PYTHON) -m pytest

test-verbose: install
	$(VENV_PYTHON) -m pytest -v

build: install
	$(VENV_PYTHON) -m build

clean:
	rm -rf .venv/
	rm -rf __pycache__/ src/__pycache__/ tests/__pycache__/
	rm -rf .pytest_cache/
	rm -rf dist/ build/
	rm -rf *.egg-info/ src/*.egg-info/

run: install
	$(VENV_PYTHON) portsprober.py --config config/ports.toml --output /tmp/node_listen.prom --verbose
	@echo "Output written to /tmp/node_listen.prom"
	@cat /tmp/node_listen.prom
