"""Fan-in detector: many accounts paying one account in a short time.

Run from /worker:  uv run python -m worker.detect_fan_in

Rules (found by looking at the data on 1-4 Sep, the tuning days):
  1. Count senders who pay the target only ONCE EVER (regular payers drop out).
  2. Only count senders who make at least MIN_SENDER_PAYMENTS payments in total
     (quiet one-off accounts look like a company's customers, not mules).
  3. The target needs at least MIN_SENDERS such senders inside the window.

Never reads is_laundering: the answer key is only used in Phase 3.
"""

from neo4j import GraphDatabase

from worker.config import settings

# Settings you can tune, on days 1-6 only (days 7-10 are the Phase 3 test).
MIN_SENDERS = 10
MIN_SENDER_PAYMENTS = 3


QUERY = """
MATCH (s:Account)-[t:SENT]->(r:Account)
WHERE s <> r

// One row per sender -> target pair. If the pair has only one payment,
// min() simply gives that payment's time and tx_id.
WITH r, s, count(t) AS times, min(t.timestamp) AS time, min(t.tx_id) AS tx_id

// BLANK 1: rule 1, the sender paid this target only once ever.
WHERE times = 1
  AND time >= datetime($start) AND time < datetime($end)

  // BLANK 2: rule 2, the sender's total payments must be at least which setting?
  AND COUNT { (s)-[:SENT]->() } >= $min_sender_payments

// One row per target: its qualifying senders and their payments.
// BLANK 3: which value from the line above holds the payment's ID?
WITH r, collect(s.id) AS senders, collect(tx_id) AS tx_ids

// BLANK 4: rule 3, at least how many senders?
WHERE size(senders) >= $min_senders

RETURN r.id AS target, senders, tx_ids
"""


def detect_fan_in(start: str, end: str) -> list[dict]:
    """Returns one candidate per suspicious target account in [start, end)."""
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        records, _, _ = driver.execute_query(
            QUERY,
            start=start,
            end=end,
            min_senders=MIN_SENDERS,
            min_sender_payments=MIN_SENDER_PAYMENTS,
        )
    return [{"pattern": "FAN-IN", "start": start, "end": end, **r.data()} for r in records]


if __name__ == "__main__":
    # One 4-day window inside the tuning days.
    candidates = detect_fan_in("2022-09-01T00:00:00", "2022-09-05T00:00:00")
    print(f"Found {len(candidates)} fan-in candidates")

    # No score yet (step 7), so show the smallest groups first:
    # in this dataset real fan-ins are small (about 10-20 senders).
    candidates.sort(key=lambda c: len(c["senders"]))
    print("\nTarget account          senders  payments")
    for c in candidates[:15]:
        print(f"{c['target']:<22} {len(c['senders']):>8}  {len(c['tx_ids']):>8}")
