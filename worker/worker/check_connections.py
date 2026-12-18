"""Checks that Neo4j and Postgres from docker-compose are reachable.

Run from /worker:  uv run python -m worker.check_connections
"""

import sys

import psycopg
from neo4j import GraphDatabase

from worker.config import settings


def check_neo4j() -> bool:
    try:
        with GraphDatabase.driver(
            settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
        ) as driver:
            driver.verify_connectivity()
        print(f"Neo4j    OK   {settings.neo4j_uri}")
        return True
    except Exception as exc:
        print(f"Neo4j    FAIL {settings.neo4j_uri}: {exc}")
        return False


def check_postgres() -> bool:
    try:
        with psycopg.connect(settings.postgres_dsn, connect_timeout=5) as conn:
            version = conn.execute("SELECT version()").fetchone()[0]
        print(f"Postgres OK   {version.split(',')[0]}")
        return True
    except Exception as exc:
        print(f"Postgres FAIL: {exc}")
        return False


if __name__ == "__main__":
    results = [check_neo4j(), check_postgres()]
    sys.exit(0 if all(results) else 1)
