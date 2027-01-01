# AML Case Manager

Graph-based anti-money-laundering detection and case management.
Finds suspicious money flows (fan-in, fan-out, cycles, scatter-gather) in a transaction graph,
turns each into an explained case, and gives investigators a workflow to review it.

> **On held-back test days, it catches 32% of laundering attempts in the four patterns it targets,
> at 8 alerts a day, and every one of those alerts contained laundering** (a small sample: 32 alerts).
> Details and limits: [docs/EVALUATION.md](docs/EVALUATION.md).

![A 12-payment laundering ring: the case's plain-English explanation, its signals and timeline, and the money flow drawn as a circle](docs/screenshots/case-cycle.png)

| Case queue | Scatter-gather case | Metrics |
|---|---|---|
| ![Case queue sorted by score](docs/screenshots/queue.png) | ![One account splits money across 13 accounts that all pass it on to one target](docs/screenshots/case-scatter-gather.png) | ![Evaluation on the held-back test days](docs/screenshots/metrics.png) |

## What it does

- **Detects** four laundering shapes in a Neo4j graph of 5 million payments: fan-in, fan-out,
  scatter-gather and cycles. Detectors never read the fraud labels; only the evaluation does.
- **Scores and merges** the findings into cases (`worker/`), saved in Postgres.
- **Explains** every case in plain language from templates, with the money flow as a graph and a
  timeline of its payments. No LLM.
- **Runs the workflow** in the API: New → In review → Escalated → Reported / Closed. The backend
  enforces the rules (a note to close, only a senior analyst closes an escalated case) and writes
  every change to an insert-only audit log in the same transaction.
- **Investigator UI** (`web/`): case queue with filters and keyboard shortcuts (`j`/`k`, `a`, `e`,
  `⌘K`), case detail, metrics and about pages. Dark first, with a light theme.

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

# Load the data and find cases (one-off; see docs/ARCHITECTURE.md and worker/)
cd worker && uv run python -m worker.load_graph && uv run python -m worker.load_patterns
uv run python -m worker.add_usd && uv run python -m worker.add_pair_counts
uv run python -m worker.run_detection     # ~40 min; --rescore reuses the last run's findings
uv run python -m worker.evaluate          # writes docs/EVALUATION.md and docs/evaluation.json

# API  → http://127.0.0.1:8000/docs
cd api && uv sync && uv run python -m app.migrate && uv run uvicorn app.main:app --reload

# Web  → http://localhost:3000  (pick a demo user in the sidebar)
cd web && npm install && npm run dev
```

Rerunning detection keeps every case an investigator has touched; only untouched new cases are
replaced. The tables are defined once, in `infra/schema.sql`, used by both the worker and the API.

## Tests and lint

```bash
cd api    && uv run ruff check . && uv run pytest
cd worker && uv run ruff check . && uv run pytest
cd web    && npm run lint && npm run build
```

The API tests include the full workflow over HTTP against a separate `aml_test` database
(skipped if Postgres isn't running). `web/e2e/workflow.mjs` clicks through the same workflow in a
headless Edge or Chrome; point it at a test setup, never real cases, because audit rows can't be
deleted.

`web/scripts/screenshots.mjs` retakes the README screenshots from a running app. It only views
pages, so it is safe on real cases:
`node web/scripts/screenshots.mjs <browser.exe> http://localhost:3000 docs/screenshots`.

CI runs the same checks on every push (`.github/workflows/ci.yml`).
