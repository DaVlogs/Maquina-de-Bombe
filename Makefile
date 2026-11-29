PYTHON ?= python3
CASE ?= accept

.PHONY: setup lint format test demo trace report

setup:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -e ".[dev]"

lint:
	ruff check .
	black --check .

format:
	ruff check --fix .
	black .

test:
	pytest -v

demo:
	$(PYTHON) -m demo.cli --case $(CASE)

trace:
	$(PYTHON) -m demo.cli --case $(CASE) --trace

report:
	@echo "Compilación del reporte en report/main.tex (pendiente de A5/A6)"