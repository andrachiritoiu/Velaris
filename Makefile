PYTHON ?= .venv/bin/python

.PHONY: test openapi check

test:
	$(PYTHON) -B -m pytest -q -p no:cacheprovider tests/backend

openapi:
	$(PYTHON) -B -m api.openapi

check: test
