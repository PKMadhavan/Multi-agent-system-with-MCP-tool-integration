"""Structured logging (JSON in production, pretty console in dev)."""
from __future__ import annotations

import logging
import os
import sys

import structlog


def configure_logging(service_name: str) -> structlog.stdlib.BoundLogger:
    """Configure structlog + stdlib logging and return a bound logger tagged
    with the calling service's name so multi-service logs stay attributable
    once they are aggregated (e.g. in `docker compose logs`).
    """
    is_prod = os.getenv("ENV", "dev") == "prod"

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=logging.INFO,
    )

    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    structlog.configure(
        processors=shared_processors
        + [
            structlog.processors.JSONRenderer()
            if is_prod
            else structlog.dev.ConsoleRenderer(colors=True)
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    return structlog.get_logger().bind(service=service_name)
