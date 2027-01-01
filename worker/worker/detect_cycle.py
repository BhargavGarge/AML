"""Cycle detector: money leaves an account and comes back to it.

    A --> B --> C --> ... --> A      (each payment later than the one before)

Run from /worker:  uv run python -m worker.detect_cycle

Rules (tuned on 1-4 Sep, the tuning days):
  1. Start from one-time payments in the window (pair_payments = 1).
  2. Grow the path one payment at a time. Each next payment must:
       - happen AFTER the previous one,
       - happen within MAX_DAYS of the first payment,
       - carry roughly the same amount in USD (between LO and HI times
         the previous payment),
       - go to an account not already in the path (no small loops inside).
  3. A path that gets back to its start account is a cycle.
  4. Keep only cycles of at least MIN_HOPS payments. A -> B -> A round trips
     are everyday life (loans paid back): about 1 in 50 is laundering.

Why grow the paths from Python, one hop at a time, instead of one Cypher
pattern like -[:SENT*3..12]->? Because the rules above prune the paths after
every hop. A variable-length pattern would build every path first and filter
at the end, and the number of paths explodes.

Never reads is_laundering: the answer key is only used in Phase 3.
"""

import time

from neo4j import GraphDatabase

from worker.config import settings

# Tune on days 1-6 only (days 7-10 are the Phase 3 test).
MIN_HOPS = 3
MAX_HOPS = 12
MAX_DAYS = 5
LO = 0.85  # the next payment is at least 85% ...
HI = 1.2  # ... and at most 120% of the previous one, in USD
BATCH_SIZE = 20_000  # open paths sent to Neo4j per call


# Rule 1: every one-time payment in the window is a possible first hop.
START_QUERY = """
MATCH (a:Account)-[t:SENT]->(b:Account)
WHERE t.pair_payments = 1
  AND t.timestamp >= datetime($start) AND t.timestamp < datetime($end)
  AND a <> b
RETURN a.id AS start, b.id AS last, t.tx_id AS tx_id,
       toString(t.timestamp) AS ts, t.amount_usd AS usd
"""

# Rule 2: one more payment for each open path.
STEP_QUERY = """
UNWIND $paths AS p
MATCH (x:Account {id: p.last})-[t:SENT]->(y:Account)
// BLANK 1: the next payment happens AFTER the previous one.
// p.last_ts is the previous payment's time. Which comparison?
WHERE t.timestamp > datetime(p.last_ts)
  AND t.timestamp < datetime(p.start_ts) + duration({days: $max_days})
  AND t.amount_usd >= $lo * p.last_usd AND t.amount_usd <= $hi * p.last_usd
  AND NOT y.id IN p.middles
RETURN p.i AS i, y.id AS next, t.tx_id AS tx_id,
       toString(t.timestamp) AS ts, t.amount_usd AS usd
"""


def detect_cycles(start: str, end: str) -> list[dict]:
    """Returns one candidate per distinct cycle starting in [start, end)."""
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        records, _, _ = driver.execute_query(START_QUERY, start=start, end=end)
        paths = [
            {
                "start": r["start"],
                "last": r["last"],
                "start_ts": r["ts"],
                "last_ts": r["ts"],
                "last_usd": r["usd"],
                "middles": [r["last"]],
                "tx_ids": [r["tx_id"]],
            }
            for r in records
        ]
        print(f"  {len(paths):,} possible first payments")

        cycles = {}  # key: the set of payments, so the same circle is kept once
        for hop in range(2, MAX_HOPS + 1):
            next_paths = []
            for i in range(0, len(paths), BATCH_SIZE):
                batch = paths[i : i + BATCH_SIZE]
                payload = [
                    {
                        "i": j,
                        "last": p["last"],
                        "start_ts": p["start_ts"],
                        "last_ts": p["last_ts"],
                        "last_usd": p["last_usd"],
                        "middles": p["middles"],
                    }
                    for j, p in enumerate(batch)
                ]
                rows, _, _ = driver.execute_query(
                    STEP_QUERY, paths=payload, max_days=MAX_DAYS, lo=LO, hi=HI
                )
                for r in rows:
                    p = batch[r["i"]]
                    tx_ids = p["tx_ids"] + [r["tx_id"]]

                    # BLANK 2 (rule 3): the path is a cycle when the next
                    # account is ... which account of the path? Use p[...].
                    if r["next"] == p["start"]:
                        # BLANK 3 (rule 4): keep it only if it has at least
                        # how many payments? Use the setting at the top.
                        if len(tx_ids) >= MIN_HOPS:
                            key = frozenset(tx_ids)
                            cycles[key] = {
                                "accounts": [p["start"]] + p["middles"],
                                "tx_ids": tx_ids,
                            }
                    elif hop < MAX_HOPS:
                        next_paths.append(
                            {
                                **p,
                                "last": r["next"],
                                "last_ts": r["ts"],
                                "last_usd": r["usd"],
                                "middles": p["middles"] + [r["next"]],
                                "tx_ids": tx_ids,
                            }
                        )
            paths = next_paths
            print(f"  hop {hop:>2}: {len(paths):>7,} open paths, {len(cycles)} cycles so far")
            if not paths:
                break

    return [{"pattern": "CYCLE", "start": start, "end": end, **c} for c in cycles.values()]


if __name__ == "__main__":
    t0 = time.time()
    candidates = detect_cycles("2022-09-01T00:00:00", "2022-09-05T00:00:00")
    print(f"Found {len(candidates)} cycle candidates in {time.time() - t0:.0f}s")

    candidates.sort(key=lambda c: len(c["tx_ids"]), reverse=True)
    print("\nStart account          payments  path")
    for c in candidates:
        path = " -> ".join(a.split("_")[1][-4:] for a in c["accounts"] + c["accounts"][:1])
        print(f"{c['accounts'][0]:<22} {len(c['tx_ids']):>8}  {path}")
