# Single image for every service in this system -- docker-compose.yml
# selects which process to run per-container via `command:`. This keeps
# the build fast (one shared layer cache) and keeps every service on an
# identical, reproducible runtime.
FROM python:3.12-slim AS base

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY data/ data/
COPY pyproject.toml .

ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1

# Overridden per-service by docker-compose.yml.
CMD ["python", "-m", "magent.agents.orchestrator_agent"]
