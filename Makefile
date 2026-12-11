PY ?= .venv/bin/python
PIP ?= .venv/bin/pip

.PHONY: setup data sample kpis mining opportunities excel bq-export report test lint format clean

setup:
	python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev,mining]"

data:
	@df -h . | tail -1; free -h | sed -n 2p
	$(PY) -m p2p.extract
	$(PY) -m p2p.validate

sample:
	$(PY) -m p2p.sample

kpis:
	$(PY) -m p2p.kpis

mining:
	$(PY) -m p2p.mining

opportunities:
	$(PY) -m p2p.opportunities

excel:
	$(PY) -m p2p.excel

bq-export:
	$(PY) -m p2p.bq_export

report:
	$(PY) -m p2p.report

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

clean:
	rm -rf data/processed/* .pytest_cache .ruff_cache
	touch data/processed/.gitkeep
