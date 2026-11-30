.PHONY: install install-docs run test lint clean schematic-pdf

# Command shortcuts for this capstone. Full documentation:
#   docs/PROJECT_TOOLING.md

VENV ?= .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
STREAMLIT := $(VENV)/bin/streamlit

# macOS: WeasyPrint needs Homebrew pango/cairo on the library path
export DYLD_FALLBACK_LIBRARY_PATH ?= /opt/homebrew/lib

install:
	python3 -m venv $(VENV)
	$(PIP) install -U pip
	$(PIP) install -e ".[dev]"

install-docs:
	$(PIP) install -e ".[docs]"

run:
	$(STREAMLIT) run app.py

test:
	$(PYTHON) -m unittest discover -s tests -v

lint:
	$(VENV)/bin/ruff check src tests app.py

# Render Mermaid -> PNG (mmdc) then Markdown -> PDF (WeasyPrint)
schematic-pdf: install-docs
	$(PYTHON) scripts/build_schematic_pdf.py

clean:
	rm -rf $(VENV) src/*.egg-info .ruff_cache
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
