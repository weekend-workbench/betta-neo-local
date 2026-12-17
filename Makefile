VENV ?= work/poc/.venv
PYTHON := $(VENV)/bin/python
RUFF := $(VENV)/bin/ruff

.DEFAULT_GOAL := help

.PHONY: help setup check test lint format-check package
help:
	@echo 'make setup | check | test | lint | format-check | package'
setup:
	test -d $(VENV) || python3.14 -m venv $(VENV)
	$(PYTHON) -m pip install -r requirements-dev.txt
check: lint format-check test
test:
	mkdir -p work/poc
	$(PYTHON) -m pytest -q tests --basetemp work/poc/pytest-agent
lint:
	$(RUFF) check custom_components/betta_neo tests tools
format-check:
	$(RUFF) format --check custom_components/betta_neo tests tools
package:
	$(PYTHON) -m tools.dev package
