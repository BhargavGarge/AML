"""Connections to the two databases, opened once and shared by all requests."""

from collections.abc import Iterator

import psycopg
from neo4j import Driver, GraphDatabase
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings

_pool: ConnectionPool | None = None
_neo4j: Driver | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            settings.postgres_dsn,
            min_size=1,
            open=True,
            max_size=5,
            kwargs={"row_factory": dict_row, "autocommit": True},
        )
    return _pool


def neo4j() -> Driver:
    global _neo4j
    if _neo4j is None:
        _neo4j = GraphDatabase.driver(
            settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
        )
    return _neo4j


def get_conn() -> Iterator[psycopg.Connection]:
    """FastAPI dependency: one Postgres connection per request.

    Connections are in autocommit mode: each read stands alone, and every write
    runs inside `with conn.transaction():`, which commits when the block ends and
    rolls back if it raises. So a status change and its audit row are saved
    together or not at all, and are saved before the response is sent.
    """
    with pool().connection() as conn:
        yield conn


def close() -> None:
    global _pool, _neo4j
    if _pool is not None:
        _pool.close()
        _pool = None
    if _neo4j is not None:
        _neo4j.close()
        _neo4j = None
