"""Scatter-gather detector: A pays several middle accounts, which all pass the
money on to one final account C.

    A --> M1 --\
    A --> M2 ---+--> C
    A --> M3 --/

Run from /worker:  uv run python -m worker.detect_scatter_gather

Rules (checked on 1-4 Sep, the tuning days: 11 candidates, all 5 known
scatter-gathers starting in that window found):
  1. Start only from fan-out-style sources: A pays at least MIN_MIDDLES accounts
     for the first and only time in the window. (Trying every A -> M -> C path
     explodes; this keeps the search small.)
  2. Each middle passes money on to C AFTER receiving it, within MAX_DAYS.
  3. The middle passes on roughly what it got: between MIN_KEPT and MAX_KEPT of it,
     in USD (amount_usd, from add_usd.py).
  4. C must be reached through at least MIN_MIDDLES different middles.

Never reads is_laundering: the answer key is only used in Phase 3.
"""

from neo4j import GraphDatabase

from worker.config import settings

# Tune on days 1-6 only (days 7-10 are the Phase 3 test).
MIN_MIDDLES = 3
MAX_DAYS = 4
MIN_KEPT = 0.8  # the middle passes on at least 80% ...
MAX_KEPT = 1.25  # ... and at most 125% of what it received


QUERY = """
// Rule 1: fan-out-style sources and their one-time receivers (the middles).
MATCH (a:Account)-[t1:SENT]->(m:Account)
WHERE t1.pair_payments = 1
  AND t1.timestamp >= datetime($start) AND t1.timestamp < datetime($end)
  AND a <> m
WITH a, collect({m: m, t1: t1}) AS fans
WHERE size(fans) >= $min_middles

// Follow the money out of each middle.
UNWIND fans AS f
WITH a, f.m AS m, f.t1 AS t1
MATCH (m)-[t2:SENT]->(c:Account)
WHERE c <> a AND c <> m
  // BLANK 1 (rule 2): the money leaves the middle AFTER it arrived.
  // Compare the two payments' timestamps: which one must be bigger?
  AND t2.timestamp > t1.timestamp
  AND t2.timestamp < t1.timestamp + duration({days: $max_days})
  // BLANK 2 (rule 3): at least MIN_KEPT of the amount that came in.
  AND t2.amount_usd >= $min_kept * t1.amount_usd
  AND t2.amount_usd <= $max_kept * t1.amount_usd

// One row per (source, final account): which middles connect them.
WITH a, c, collect(DISTINCT m.id) AS middles,
     collect(t1.tx_id) + collect(t2.tx_id) AS tx_ids

// BLANK 3 (rule 4): at least how many different middles? Use the parameter.
WHERE size(middles) >= $min_middles

RETURN a.id AS source, c.id AS target, middles, tx_ids
"""


def detect_scatter_gather(start: str, end: str) -> list[dict]:
    """Returns one candidate per (source, final account) pair in [start, end)."""
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        records, _, _ = driver.execute_query(
            QUERY,
            start=start,
            end=end,
            min_middles=MIN_MIDDLES,
            max_days=MAX_DAYS,
            min_kept=MIN_KEPT,
            max_kept=MAX_KEPT,
        )
    return [{"pattern": "SCATTER-GATHER", "start": start, "end": end, **r.data()} for r in records]


if __name__ == "__main__":
    candidates = detect_scatter_gather("2022-09-01T00:00:00", "2022-09-05T00:00:00")
    print(f"Found {len(candidates)} scatter-gather candidates")

    candidates.sort(key=lambda c: len(c["middles"]), reverse=True)
    print("\nSource account         Final account          middles  payments")
    for c in candidates:
        print(f"{c['source']:<22} {c['target']:<22} {len(c['middles']):>7}  {len(c['tx_ids']):>8}")
