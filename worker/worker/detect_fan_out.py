"""Fan-out detector: one account paying many accounts in a short time.

Run from /worker:  uv run python -m worker.detect_fan_out

The mirror image of detect_fan_in.py. Rules (checked on 1-4 Sep, the tuning days):
  1. Count receivers the source pays only ONCE EVER.
  2. The source needs at least MIN_RECEIVERS such receivers inside the window.

Unlike fan-in, there is no "busy accounts only" rule: on the tuning days it only
removed real receivers and pushed real fan-outs down the list.

Never reads is_laundering: the answer key is only used in Phase 3.
"""

from neo4j import GraphDatabase

from worker.config import settings

# Tune on days 1-6 only (days 7-10 are the Phase 3 test).
MIN_RECEIVERS = 10


QUERY = """
MATCH (s:Account)-[t:SENT]->(r:Account)
WHERE s <> r

// One row per source -> receiver pair.
// BLANK 1: in fan-in the group was (r, s). Which account is the centre now?
WITH s, r, count(t) AS times, min(t.timestamp) AS time, min(t.tx_id) AS tx_id

WHERE times = 1
  AND time >= datetime($start) AND time < datetime($end)

// One row per source: its receivers and their payments.
// BLANK 2: whose IDs do we collect now: the senders' or the receivers'?
WITH s, collect(r.id) AS receivers, collect(tx_id) AS tx_ids

// BLANK 3: at least how many receivers? Use the parameter.
WHERE size(receivers) >= $min_receivers

RETURN s.id AS source, receivers, tx_ids
"""


def detect_fan_out(start: str, end: str) -> list[dict]:
    """Returns one candidate per suspicious source account in [start, end)."""
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        records, _, _ = driver.execute_query(
            QUERY, start=start, end=end, min_receivers=MIN_RECEIVERS
        )
    return [{"pattern": "FAN-OUT", "start": start, "end": end, **r.data()} for r in records]


if __name__ == "__main__":
    candidates = detect_fan_out("2022-09-01T00:00:00", "2022-09-05T00:00:00")
    print(f"Found {len(candidates)} fan-out candidates")

    candidates.sort(key=lambda c: len(c["receivers"]), reverse=True)
    print("\nSource account          receivers  payments")
    for c in candidates:
        print(f"{c['source']:<22} {len(c['receivers']):>10}  {len(c['tx_ids']):>8}")
