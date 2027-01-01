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
  4. Save the cases. Cases an investigator has touched (assigned, moved on,
     noted) are kept as they are; only untouched NEW cases are replaced.
     A new case that shares a payment with a kept case is skipped: that
     money trail is already being worked on.

Never reads is_laundering: the answer key is only used in Phase 3.
"""

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from neo4j import GraphDatabase
from psycopg.types.json import Jsonb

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

SCHEMA_FILE = Path(__file__).resolve().parents[2] / "infra" / "schema.sql"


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
                "amount_usd": round(sum(txs[t]["amount_usd"] for t in tx_ids), 2),
                # Each candidate's own structure (source, target, middles ...),
                # so the API can explain each pattern of a merged case.
                "members": members,
            }
        )
    return cases


UNTOUCHED = """
    status = 'NEW' AND assignee_id IS NULL
    AND NOT EXISTS (SELECT 1 FROM notes n WHERE n.case_id = cases.case_id)
    AND NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.case_id = cases.case_id)
"""


def save_cases(cases: list[dict], started: datetime, parameters: dict) -> int:
    """Replace untouched cases with the new ones. Returns how many were saved."""
    with psycopg.connect(settings.postgres_dsn) as conn:
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        conn.execute(f"DELETE FROM cases WHERE {UNTOUCHED}")
        # Number new cases straight after the highest kept one (1 if none are kept).
        conn.execute(
            "SELECT setval(pg_get_serial_sequence('cases', 'case_id'),"
            " COALESCE(MAX(case_id), 0) + 1, false) FROM cases"
        )
        kept_txs = {r[0] for r in conn.execute("SELECT tx_id FROM case_transactions")}
        run_id = conn.execute(
            "INSERT INTO detection_runs (started_at, parameters) VALUES (%s, %s) RETURNING run_id",
            (started, Jsonb(parameters)),
        ).fetchone()[0]

        saved = 0
        with conn.cursor() as cur:
            for c in cases:
                if kept_txs.intersection(c["tx_ids"]):
                    continue
                cur.execute(
                    """INSERT INTO cases (patterns, score, accounts, reasons, first_seen,
                           last_seen, amount_usd, members, detection_run_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING case_id""",
                    (
                        c["patterns"],
                        c["score"],
                        c["accounts"],
                        c["reasons"],
                        c["first_seen"],
                        c["last_seen"],
                        c["amount_usd"],
                        Jsonb(c["members"]),
                        run_id,
                    ),
                )
                case_id = cur.fetchone()[0]
                cur.executemany(
                    "INSERT INTO case_transactions (case_id, tx_id) VALUES (%s, %s)",
                    [(case_id, tx) for tx in c["tx_ids"]],
                )
                saved += 1
        conn.execute(
            "UPDATE detection_runs SET finished_at = now(), case_count = %s WHERE run_id = %s",
            (saved, run_id),
        )
    return saved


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
    started = datetime.now(UTC)
    rescore = "--rescore" in sys.argv
    if rescore:
        candidates = json.loads(CANDIDATES_FILE.read_text(encoding="utf-8"))
    else:
        candidates = detect_all()

    print(f"\n{len(candidates):,} candidates. Looking up their payments ...")
    txs = fetch_transactions({tx for c in candidates for tx in c["tx_ids"]})
    for c in candidates:
        c["score"], c["reasons"] = score(c, txs)

    cases = merge_into_cases(candidates, txs)
    parameters = {
        "windows": WINDOWS,
        "detectors": [d.__name__ for d in DETECTORS],
        "rescore_only": rescore,
        "candidates": len(candidates),
    }
    saved = save_cases(cases, started, parameters)

    cases.sort(key=lambda c: c["score"], reverse=True)
    print(
        f"Saved {saved:,} of {len(cases):,} cases to Postgres in {time.time() - t0:.0f}s"
        " (cases already being worked on are kept)\n"
    )
    print("score  patterns                    accounts  payments")
    for c in cases[:20]:
        print(
            f"{c['score']:>5}  {'+'.join(c['patterns']):<26} {len(c['accounts']):>9}"
            f"  {len(c['tx_ids']):>8}"
        )


if __name__ == "__main__":
    main()
