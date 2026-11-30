# Envoltura de tasks.py (en Windows sin make, usa directamente: python tasks.py <tarea>)
PY ?= python
CASE ?= accept

.PHONY: setup gen test test-lento demo trace medir report todo

setup:
	$(PY) tasks.py setup
gen:
	$(PY) tasks.py gen
test:
	$(PY) tasks.py test
test-lento:
	$(PY) tasks.py test-lento
demo:
	$(PY) tasks.py demo $(CASE)
trace:
	$(PY) tasks.py trace $(CASE)
medir:
	$(PY) tasks.py medir
report:
	$(PY) tasks.py report
todo:
	$(PY) tasks.py todo
