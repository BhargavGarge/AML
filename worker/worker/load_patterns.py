"""Loads HI-Small_Patterns.txt (the answer key) into Postgres.

Run from /worker:  uv run python -m worker.load_patterns

Three stages:
  1. Read the patterns file into a list of attempts and their transaction lines.
  2. Ask Neo4j which payment (tx_id) each line is, by matching on content.
  3. Save two tables in Postgres:
       attempts               one row per laundering attempt (id, pattern type)
       attempt_transactions   one row per payment in an attempt (tx_id -> attempt)

Neo4j must already hold the full graph (worker.load_graph).
"""

from datetime import datetime

import psycopg
from neo4j import GraphDatabase

from worker.config import settings

PATTERNS = f"{settings.data_dir}/HI-Small_Patterns.txt"


# ---------------------------------------------------------------------------
# Stage 1: read the patterns file (same idea as cell 1 in your notebook)
# ---------------------------------------------------------------------------
def parse_patterns() -> tuple[list[dict], list[dict]]:
    attempts = []  # [{"attempt_id": 1, "pattern_type": "FAN-OUT"}, ...]
    lines = []  # one dict per transaction line, tagged with its attempt_id
    attempt_id = 0

    with open(PATTERNS) as f:
        for line in f:
            line = line.strip()

            if line.startswith("BEGIN"):
                # A new attempt starts: next attempt number.
                attempt_id += 1
                pattern_type = line.split(" - ")[1].split(":")[0]
                attempts.append({"attempt_id": attempt_id, "pattern_type": pattern_type})

            elif line.startswith("END") or line == "":
                continue

            else:
                v = line.split(",")
                lines.append(
                    {
                        "attempt_id": attempt_id,
                        # Same ID format and timestamp format as load_graph.py
                        "from_id": v[1] + "_" + v[2],
                        "to_id": v[3] + "_" + v[4],
                        "timestamp": datetime.strptime(v[0], "%Y/%m/%d %H:%M").isoformat(),
                        "amount_received": float(v[5]),
                        "receiving_currency": v[6],
                        "amount_paid": float(v[7]),
                        "payment_currency": v[8],
                        "payment_format": v[9],
                    }
                )
    return attempts, lines


# ---------------------------------------------------------------------------
# Stage 2: find each line's tx_id in Neo4j
# ---------------------------------------------------------------------------
# For each line: jump straight to the two accounts (fast, thanks to your
# account_id constraint), then pick the payment between them whose details match.
MATCH_QUERY = """
UNWIND $lines AS line
MATCH (s:Account {id: line.from_id})-[t:SENT]->(r:Account {id: line.to_id})
WHERE t.timestamp = datetime(line.timestamp)
  AND t.amount_paid = line.amount_paid
  AND t.payment_currency = line.payment_currency
  AND t.amount_received = line.amount_received
  AND t.receiving_currency = line.receiving_currency
  AND t.format = line.payment_format
RETURN line.attempt_id AS attempt_id, t.tx_id AS tx_id
"""


def find_tx_ids(lines: list[dict]) -> list[dict]:
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        records, _, _ = driver.execute_query(MATCH_QUERY, lines=lines)
    return [r.data() for r in records]


# ---------------------------------------------------------------------------
# Stage 3: save to Postgres
# ---------------------------------------------------------------------------
# The script starts fresh each run, so running it twice never makes duplicates.
SCHEMA = """
DROP TABLE IF EXISTS attempt_transactions;
DROP TABLE IF EXISTS attempts;

CREATE TABLE attempts (
    attempt_id   INTEGER PRIMARY KEY,
    pattern_type TEXT    NOT NULL
);

CREATE TABLE attempt_transactions (
    -- PRIMARY KEY: a payment is never in two attempts (checked in Phase 1),
    -- so Postgres refuses a second row with the same tx_id.
    tx_id      BIGINT  PRIMARY KEY,

    -- Every attempt_id here must exist in the attempts table.
    attempt_id INTEGER NOT NULL REFERENCES attempts (attempt_id)
);
"""


def save(attempts: list[dict], matches: list[dict]) -> None:
    with psycopg.connect(settings.postgres_dsn) as conn:
        conn.execute(SCHEMA)
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO attempts (attempt_id, pattern_type)"
                " VALUES (%(attempt_id)s, %(pattern_type)s)",
                attempts,
            )
            cur.executemany(
                "INSERT INTO attempt_transactions (tx_id, attempt_id)"
                " VALUES (%(tx_id)s, %(attempt_id)s)",
                matches,
            )
    # Leaving the "with" block saves (commits) everything at once.


def show_summary() -> None:
    """Prints attempts per pattern type, as a little bar chart, read back from Postgres."""
    with psycopg.connect(settings.postgres_dsn) as conn:
        rows = conn.execute(
            """
            SELECT a.pattern_type, count(DISTINCT a.attempt_id), count(t.tx_id)
            FROM attempts a
            LEFT JOIN attempt_transactions t ON t.attempt_id = a.attempt_id
            GROUP BY a.pattern_type
            ORDER BY a.pattern_type
            """
        ).fetchall()
    print("\nPattern           attempts  payments")
    for pattern, n_attempts, n_payments in rows:
        print(f"{pattern:<16} {n_attempts:>8}  {n_payments:>8}  {'#' * (n_attempts // 2)}")


if __name__ == "__main__":
    attempts, lines = parse_patterns()
    print(f"Read {len(attempts)} attempts with {len(lines):,} payment lines")

    matches = find_tx_ids(lines)
    print(f"Matched {len(matches):,} of {len(lines):,} lines to a payment in Neo4j")

    save(attempts, matches)
    print("Saved to Postgres")
    show_summary()
