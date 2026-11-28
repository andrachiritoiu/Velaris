PYTHON ?= .venv/bin/python

.PHONY: test openapi check

test:
	$(PYTHON) -B -m pytest -q -p no:cacheprovider tests

openapi:
	$(PYTHON) -B -m api.openapi

check: test
