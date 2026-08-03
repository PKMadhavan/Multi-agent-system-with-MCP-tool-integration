#!/usr/bin/env bash
# Starts every MCP tool server and agent as a background process on
# localhost, using the ports/URLs from .env / config defaults. Useful for
# local development and for running `make eval` without Docker.
#
# Usage: source scripts/run_all_local.sh   (then Ctrl+C or `stop_all` to tear down)
set -euo pipefail

PIDS=()

start() {
  echo "starting: $*"
  "$@" &
  PIDS+=($!)
}

stop_all() {
  echo "stopping ${#PIDS[@]} background services..."
  kill "${PIDS[@]}" 2>/dev/null || true
}
trap stop_all EXIT

start python3 -m magent.mcp_tools.calculator_server
start python3 -m magent.mcp_tools.web_search_server
start python3 -m magent.mcp_tools.knowledge_base_server
sleep 2

start python3 -m magent.agents.research_agent
start python3 -m magent.agents.data_agent
sleep 1

start python3 -m magent.agents.orchestrator_agent
sleep 2

echo "all services started. orchestrator: http://${ORCHESTRATOR_HOST:-localhost}:${ORCHESTRATOR_PORT:-8000}"
wait
