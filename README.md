# AML Case Manager

Graph-based anti-money-laundering detection and case management.
Finds suspicious money flows (fan-in, fan-out, cycles, scatter-gather) in a transaction graph,
turns each into an explained case, and gives investigators a workflow to review it.

> Headline result goes here after Phase 3: "Catches X% of laundering attempts at Y alerts per day."

## Repo layout

| Folder    | What it is                                                   |
|-----------|--------------------------------------------------------------|
| `web/`    | Next.js (App Router, TypeScript, Tailwind) frontend           |
| `api/`    | FastAPI backend                                              |
| `worker/` | Data loading, detection and evaluation jobs (Python)         |
| `infra/`  | Docker Compose for local Neo4j + Postgres                    |
| `docs/`   | Architecture and evaluation write-ups                        |
| `data/`   | Dataset files (git-ignored, see `data/README.md`)            |

## Run locally

Requirements: Docker, Node 22+, [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env

# Databases
docker compose -f infra/docker-compose.yml --env-file .env up -d
#   Neo4j browser: http://localhost:7474  (neo4j / amlpassword)
#   Postgres:      localhost:5432         (aml / aml)

# Check the worker can reach both
cd worker && uv sync && uv run python -m worker.check_connections

# API  → http://localhost:8000/health  and  /docs
cd api && uv sync && uv run uvicorn app.main:app --reload

# Web  → http://localhost:3000
cd web && npm install && npm run dev
```

## Tests and lint

```bash
cd api    && uv run ruff check . && uv run pytest
cd worker && uv run ruff check . && uv run pytest
cd web    && npm run lint && npm run build
```

CI runs the same checks on every push (`.github/workflows/ci.yml`).
