"""Phase 2 step 8: run every detector, score the candidates, merge them into cases
and save the cases in Postgres.

Run from /worker:  uv run python -m worker.run_detection
Rescore only:      uv run python -m worker.run_detection --rescore
  (reuses the candidates saved by the last full run, in data/candidates.json,
  so a scoring change takes a minute instead of the ~40-minute detection run)

How it works:
  1. Split the data into windows (see WINDOWS) and run the 4 detectors on each window.
  2. Look up each candidate's payments (time, USD amount) and score it
     (scoring.py).
  3. Merge candidates that share a payment into ONE case: an investigator
     should not open the same money trail twice. A case keeps every
     pattern and reason of its candidates, and the highest score.
  4. Replace the cases table with the new cases.

Step 4 wipes earlier cases. That is fine while nobody works on cases yet.
Phase 4 (case workflow) must change it, so investigators' work is kept.

Never reads is_laundering: the answer key is only used in Phase 3.
"""

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from neo4j import GraphDatabase

from worker.config import settings
from worker.detect_cycle import detect_cycles
from worker.detect_fan_in import detect_fan_in
from worker.detect_fan_out import detect_fan_out
from worker.detect_scatter_gather import detect_scatter_gather
from worker.scoring import MULTI_PATTERN_BONUS, accounts_of, score

# Windows line up with the Phase 3 split: 1-6 Sep are the tuning days,
# 7-10 Sep the test days (and 11-18 Sep a thin tail of late payments).
# No window crosses 7 Sep, so no case mixes tuning and test payments.
WINDOWS = [
    ("2022-09-01", "2022-09-05"),
    ("2022-09-05", "2022-09-07"),
    ("2022-09-07", "2022-09-11"),
    ("2022-09-11", "2022-09-19"),
]

DETECTORS = [detect_fan_in, detect_fan_out, detect_scatter_gather, detect_cycles]

CANDIDATES_FILE = Path(settings.data_dir) / "candidates.json"

TX_INDEX = "CREATE INDEX sent_tx_id IF NOT EXISTS FOR ()-[t:SENT]-() ON (t.tx_id)"

TX_QUERY = """
UNWIND $ids AS id
MATCH ()-[t:SENT {tx_id: id}]->()
RETURN t.tx_id AS tx_id, t.timestamp.epochSeconds AS ts, t.amount_usd AS amount_usd
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    case_id     SERIAL PRIMARY KEY,
    patterns    TEXT[]      NOT NULL,
    score       INTEGER     NOT NULL CHECK (score BETWEEN 0 AND 100),
    accounts    TEXT[]      NOT NULL,
    reasons     TEXT[]      NOT NULL,
    first_seen  TIMESTAMPTZ NOT NULL,
    last_seen   TIMESTAMPTZ NOT NULL,
    status      TEXT        NOT NULL DEFAULT 'NEW',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS case_transactions (
    case_id INTEGER NOT NULL REFERENCES cases (case_id) ON DELETE CASCADE,
    tx_id   BIGINT  NOT NULL,
    PRIMARY KEY (case_id, tx_id)
);
"""


def windows() -> list[tuple[str, str]]:
    return [(f"{a}T00:00:00", f"{b}T00:00:00") for a, b in WINDOWS]


def fetch_transactions(tx_ids: set[int]) -> dict[int, dict]:
    """tx_id -> {timestamp, amount_usd}, looked up through the tx_id index."""
    txs = {}
    ids = sorted(tx_ids)
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        driver.execute_query(TX_INDEX)
        driver.execute_query("CALL db.awaitIndexes(1800)")
        for i in range(0, len(ids), 20_000):
            rows, _, _ = driver.execute_query(TX_QUERY, ids=ids[i : i + 20_000])
            for r in rows:
                txs[r["tx_id"]] = {
                    "timestamp": datetime.fromtimestamp(r["ts"], UTC),
                    "amount_usd": r["amount_usd"],
                }
    return txs


def merge_into_cases(candidates: list[dict], txs: dict[int, dict]) -> list[dict]:
    """Candidates that share a payment end up in the same case (union-find)."""
    parent = list(range(len(candidates)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner = {}  # tx_id -> first candidate that has it
    for i, c in enumerate(candidates):
        for tx in c["tx_ids"]:
            if tx in owner:
                parent[find(i)] = find(owner[tx])
            else:
                owner[tx] = i

    groups: dict[int, list[dict]] = {}
    for i, c in enumerate(candidates):
        groups.setdefault(find(i), []).append(c)

    cases = []
    for members in groups.values():
        tx_ids = sorted({tx for c in members for tx in c["tx_ids"]})
        times = [txs[t]["timestamp"] for t in tx_ids]
        members.sort(key=lambda c: c["score"], reverse=True)
        cases.append(
            {
                "patterns": sorted({c["pattern"] for c in members}),
                "score": min(
                    100,
                    members[0]["score"]
                    + MULTI_PATTERN_BONUS * (len({c["pattern"] for c in members}) - 1),
                ),
                "accounts": list(dict.fromkeys(a for c in members for a in accounts_of(c))),
                "reasons": [f"{c['pattern']}: {r}" for c in members for r in c["reasons"]],
                "first_seen": min(times),
                "last_seen": max(times),
                "tx_ids": tx_ids,
            }
        )
    return cases


def save_cases(cases: list[dict]) -> None:
    with psycopg.connect(settings.postgres_dsn) as conn:
        conn.execute(SCHEMA)
        conn.execute("TRUNCATE cases RESTART IDENTITY CASCADE")
        with conn.cursor() as cur:
            for c in cases:
                cur.execute(
                    """INSERT INTO cases (patterns, score, accounts, reasons, first_seen, last_seen)
                       VALUES (%s, %s, %s, %s, %s, %s) RETURNING case_id""",
                    (
                        c["patterns"],
                        c["score"],
                        c["accounts"],
                        c["reasons"],
                        c["first_seen"],
                        c["last_seen"],
                    ),
                )
                case_id = cur.fetchone()[0]
                cur.executemany(
                    "INSERT INTO case_transactions (case_id, tx_id) VALUES (%s, %s)",
                    [(case_id, tx) for tx in c["tx_ids"]],
                )


def detect_all() -> list[dict]:
    candidates = []
    for start, end in windows():
        for detect in DETECTORS:
            t = time.time()
            found = detect(start, end)
            candidates += found
            print(
                f"{start[:10]} .. {end[:10]}  {detect.__name__:<22} {len(found):>5}"
                f"  ({time.time() - t:.0f}s)"
            )
    CANDIDATES_FILE.write_text(json.dumps(candidates), encoding="utf-8")
    return candidates


def main() -> None:
    t0 = time.time()
    if "--rescore" in sys.argv:
        candidates = json.loads(CANDIDATES_FILE.read_text(encoding="utf-8"))
    else:
        candidates = detect_all()

    print(f"\n{len(candidates):,} candidates. Looking up their payments ...")
    txs = fetch_transactions({tx for c in candidates for tx in c["tx_ids"]})
    for c in candidates:
        c["score"], c["reasons"] = score(c, txs)

    cases = merge_into_cases(candidates, txs)
    save_cases(cases)

    cases.sort(key=lambda c: c["score"], reverse=True)
    print(f"Saved {len(cases):,} cases to Postgres in {time.time() - t0:.0f}s\n")
    print("score  patterns                    accounts  payments")
    for c in cases[:20]:
        print(
            f"{c['score']:>5}  {'+'.join(c['patterns']):<26} {len(c['accounts']):>9}"
            f"  {len(c['tx_ids']):>8}"
        )


if __name__ == "__main__":
    main()
