"""Create or update the Postgres tables.  Run from /api:  uv run python -m app.migrate"""

import psycopg

from app.config import settings


def migrate(dsn: str = settings.postgres_dsn) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(settings.schema_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    migrate()
    print(f"Schema applied from {settings.schema_file}")
