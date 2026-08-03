# Multi-Agent System with MCP Tool Integration & A2A Orchestration

A production-shaped multi-agent system: an **orchestrator agent** routes
tasks to two **specialist agents** over the **A2A (agent-to-agent)
protocol**; each specialist calls out to sandboxed tools exposed as
**MCP (Model Context Protocol) servers**. The domain is cleantech &
climate-policy Q&A (carbon pricing, renewable incentives, grid storage,
emissions reporting) plus arithmetic, evaluated against a 12-task
benchmark.

Everything in this repo runs and is fully tested **offline, with no API
key** (a deterministic mock LLM + a dependency-free local embedding
function stand in for OpenAI). Set `LLM_PROVIDER=openai` and an
`OPENAI_API_KEY` to switch to real GPT-4o-mini reasoning and
`text-embedding-3-small` embeddings without changing any code.

```
Stack: Python · FastAPI · LangChain · GPT-4o-mini · ChromaDB · MCP · A2A · OpenAI API
```

## Architecture

```mermaid
flowchart LR
    U[User / CLI] -- A2A: send_task --> O[Orchestrator Agent]

    O -- A2A: send_task --> R[Research Agent]
    O -- A2A: send_task --> D[Data Agent]

    R -- MCP: kb_search --> KB[(knowledge_base MCP server<br/>ChromaDB)]
    R -- MCP: web_search --> WS[web_search MCP server<br/>Tavily / offline fallback]
    D -- MCP: calculate --> CALC[calculator MCP server<br/>sandboxed arithmetic]

    subgraph Guardrails
      G1[Ingress validation]
      G2[Tool-call budget]
      G3[Egress validation]
    end
    O -.-> Guardrails
    R -.-> Guardrails
    D -.-> Guardrails
```

Every MCP server sits behind a **bearer-token authorization boundary**
and every MCP tool call goes through a client with **timeout, bounded
retry, and a circuit breaker** — an unhealthy tool server fails fast
instead of hanging every agent that depends on it. Every agent's task
handler runs through shared **guardrails**: ingress validation (empty
input, oversized input, prompt-injection-shaped input), a per-task
tool-call budget, and egress validation (no empty/unattributed
responses). The orchestrator falls back to the second specialist if its
first routing choice fails.

## Quickstart

```bash
python3 -m venv venv && source venv/bin/activate
make install

# Populate the knowledge base (offline, local embeddings by default)
make build-kb

# Start every service on localhost (Ctrl+C to stop)
make run-all
```

In another shell:

```bash
make ask Q="What is a carbon tax?"
make ask Q="Calculate sqrt(144) + 10"

# Run the full benchmark against the live stack
make eval
```

### Docker

```bash
cp .env.example .env      # optionally set OPENAI_API_KEY / TAVILY_API_KEY
docker compose up --build
curl -X POST http://localhost:8000/a2a/tasks/send \
  -H "Content-Type: application/json" \
  -d '{"message": {"role": "user", "content": "What is a carbon tax?"}}'
```

## Evaluation

`make eval` drives the live orchestrator through
[`src/magent/evaluation/benchmark.json`](src/magent/evaluation/benchmark.json)
(7 research + 5 numeric tasks) and scores each task **structurally**:
correct routing, a non-empty guardrail-passing artifact, and — task-type
specific — the expected source document / keywords retrieved, or the
expected numeric value computed. This is what "task completion" means in
this benchmark by default, and it's exact and reproducible without an
API key:

```
Task completion (structural): 12/12 (100%)
```

With `LLM_PROVIDER=openai` set, the harness additionally reports an
LLM-as-judge 1-5 answer-quality score, reported separately — that check
is additive and never required for the completion metric above.

## Project structure

```
src/magent/
  config.py, logging_config.py       # settings, structured logging
  llm/provider.py                    # OpenAI GPT-4o-mini + offline mock provider
  guardrails/validators.py           # ingress/egress validation, tool-call budget, PII redaction
  mcp_tools/
    auth.py                          # bearer-token authorization boundary (middleware)
    client.py                        # MCP client: timeout + retry + circuit breaker
    calculator_server.py / _logic.py
    web_search_server.py  / _logic.py
    knowledge_base_server.py / _logic.py   # ChromaDB-backed RAG
  a2a/
    models.py                        # AgentCard, Task, TaskState, Message, Artifact
    server.py                        # reusable A2A FastAPI app builder
    client.py                        # A2A client (discovery + send_task)
  agents/
    orchestrator_agent.py            # routes + falls back over A2A
    research_agent.py                # RAG via knowledge_base, web_search fallback
    data_agent.py                    # arithmetic via the calculator tool
  ingestion/build_kb.py              # batch-loads data/knowledge_base/*.md
  evaluation/                        # benchmark.json, judge.py, run_eval.py
data/knowledge_base/                 # source docs for the RAG knowledge base
tests/                               # 46 tests, no network/API key required
scripts/ask.py                       # CLI A2A client
docker-compose.yml, Dockerfile       # 7-service stack (3 tools + 3 agents + KB loader)
```

## Design decisions & scope notes

**MCP authorization boundary.** The MCP spec's native auth path
(`AuthSettings` + `TokenVerifier`) implements a full OAuth 2.1 resource
server, which is the right shape for a public-facing MCP server with
untrusted clients. These tool servers are internal (only called by
agents inside the same deployment), so the authorization boundary here is
a shared-secret bearer token enforced as ASGI middleware — simpler,
fully within test coverage, and documented here as the deliberate
trade-off; the OAuth path is a natural upgrade for a public deployment.

**A2A scope.** This implements the synchronous subset of A2A — a task is
resolved and returned in a terminal state (`completed`/`failed`) within
one request, which is sufficient since every specialist call in this
system resolves in well under a second. The full spec also defines
JSON-RPC streaming (`message/stream`) and asynchronous push
notifications for long-running tasks; those are natural extension
points, not needed by this task graph, and not implemented here.

**Data agent scope.** `data_agent` extracts and evaluates a clean
arithmetic expression embedded in a question ("Calculate 1200 * 0.35 -
40"), not open-ended natural-language math word problems ("what's 20%
of my rent if my rent went up by 3 people splitting it"). This is a
regex-based extractor by design (fast, deterministic, fully unit
tested), not an LLM parse — a documented limitation, not a bug.

**Offline-by-default.** `LLM_PROVIDER=mock` and `EMBEDDING_PROVIDER=local`
are the defaults specifically so this repo is clonable and fully
testable/runnable/evaluable with zero external dependencies or cost. Both
are one env var away from the real OpenAI-backed implementations.

## Testing

```bash
make test    # 46 tests: guardrails, calculator sandboxing, RAG retrieval,
             # MCP auth boundary, A2A task lifecycle, orchestrator routing,
             # evaluation scoring -- all offline, no servers required
```

CI (`.github/workflows/ci.yml`) runs lint + the full test suite + a
Docker build on every push.

## License

MIT — see [LICENSE](LICENSE).
