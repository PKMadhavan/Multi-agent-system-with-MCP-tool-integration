"""Central configuration, loaded from environment variables / .env.

Every service in this system (MCP tool servers, A2A agents, orchestrator,
evaluation harness) imports its settings from here so that there is a single
source of truth for ports, URLs, secrets, and safety limits.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- LLM ---
    llm_provider: str = Field(default="mock", description="'openai' or 'mock'")
    openai_api_key: str | None = Field(default=None)
    openai_model: str = Field(default="gpt-4o-mini")

    # --- MCP servers (tool providers) ---
    mcp_auth_token: str = Field(default="dev-shared-secret", description="Shared bearer token MCP servers require from callers")
    mcp_calculator_url: str = Field(default="http://localhost:9001")
    mcp_web_search_url: str = Field(default="http://localhost:9002")
    mcp_knowledge_base_url: str = Field(default="http://localhost:9003")
    tavily_api_key: str | None = Field(default=None)

    mcp_calculator_host: str = Field(default="0.0.0.0")
    mcp_calculator_port: int = Field(default=9001)
    mcp_web_search_host: str = Field(default="0.0.0.0")
    mcp_web_search_port: int = Field(default=9002)
    mcp_knowledge_base_host: str = Field(default="0.0.0.0")
    mcp_knowledge_base_port: int = Field(default=9003)

    # --- MCP client failure-mode tuning ---
    mcp_call_timeout_seconds: float = Field(default=8.0)
    mcp_max_retries: int = Field(default=2)
    mcp_circuit_breaker_threshold: int = Field(default=3, description="Consecutive failures before a server is marked unhealthy")
    mcp_circuit_breaker_cooldown_seconds: float = Field(default=30.0)

    # --- A2A agents ---
    research_agent_url: str = Field(default="http://localhost:8100")
    data_agent_url: str = Field(default="http://localhost:8200")
    orchestrator_url: str = Field(default="http://localhost:8000")

    research_agent_host: str = Field(default="0.0.0.0")
    research_agent_port: int = Field(default=8100)
    data_agent_host: str = Field(default="0.0.0.0")
    data_agent_port: int = Field(default=8200)
    orchestrator_host: str = Field(default="0.0.0.0")
    orchestrator_port: int = Field(default=8000)

    # --- Vector store ---
    chroma_persist_dir: str = Field(default="./data/chroma")
    kb_source_dir: str = Field(default="./data/knowledge_base")
    embedding_provider: str = Field(default="local", description="'openai' or 'local' (deterministic, offline, dev/test only)")

    # --- Guardrails ---
    max_tool_calls_per_task: int = Field(default=6)
    max_a2a_hops_per_task: int = Field(default=4)
    task_timeout_seconds: float = Field(default=30.0)
    max_query_chars: int = Field(default=2000)

    @property
    def llm_is_live(self) -> bool:
        return self.llm_provider == "openai" and bool(self.openai_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
