.PHONY: install test lint build-kb run-calculator run-web-search run-knowledge-base \
        run-research-agent run-data-agent run-orchestrator run-all eval docker-up docker-down ask

PYTHON ?= python3
export PYTHONPATH := src

install:
	$(PYTHON) -m pip install -r requirements-dev.txt

test:
	$(PYTHON) -m pytest tests/ -v

lint:
	ruff check src tests

build-kb:
	$(PYTHON) -m magent.ingestion.build_kb

run-calculator:
	$(PYTHON) -m magent.mcp_tools.calculator_server

run-web-search:
	$(PYTHON) -m magent.mcp_tools.web_search_server

run-knowledge-base:
	$(PYTHON) -m magent.mcp_tools.knowledge_base_server

run-research-agent:
	$(PYTHON) -m magent.agents.research_agent

run-data-agent:
	$(PYTHON) -m magent.agents.data_agent

run-orchestrator:
	$(PYTHON) -m magent.agents.orchestrator_agent

# Runs every service as a background process on localhost. Ctrl+C to stop.
run-all:
	bash scripts/run_all_local.sh

# Requires the full stack already running (`make run-all` in another shell,
# or `make docker-up`).
eval:
	$(PYTHON) -m magent.evaluation.run_eval

ask:
	$(PYTHON) scripts/ask.py "$(Q)"

docker-up:
	docker compose up --build

docker-down:
	docker compose down -v
