"""Adds pair_payments to every payment, and an index on timestamp.

Run from /worker:  uv run python -m worker.add_pair_counts

pair_payments = how many payments the sender has EVER made to this receiver.
Every detector asks "is this the only payment ever from s to r?". Working that out
means counting all 5 million payments, so we do it once here and store the answer:
detectors then just check t.pair_payments = 1.

The timestamp index lets "payments between these dates" skip straight to those days.
Running it again simply overwrites pair_payments with the same values.
"""

import time

from neo4j import GraphDatabase

from worker.config import settings

# One account at a time: group its outgoing payments by receiver, count each
# group, and write the count on every payment in it. 2,000 accounts per batch.
PAIR_QUERY = """
MATCH (s:Account)
CALL (s) {
  MATCH (s)-[t:SENT]->(r:Account)
  WITH r, collect(t) AS payments
  UNWIND payments AS t
  SET t.pair_payments = size(payments)
} IN TRANSACTIONS OF 2000 ROWS
"""

INDEX_QUERIES = [
    "CREATE INDEX sent_timestamp IF NOT EXISTS FOR ()-[t:SENT]-() ON (t.timestamp)",
    # Lets detectors jump straight to "only payment ever, between these dates".
    "CREATE INDEX sent_pair_time IF NOT EXISTS"
    " FOR ()-[t:SENT]-() ON (t.pair_payments, t.timestamp)",
]


def main() -> None:
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        print("Writing pair_payments on all payments ...")
        started = time.time()
        # IN TRANSACTIONS needs an auto-commit session, not execute_query.
        with driver.session() as session:
            session.run(PAIR_QUERY).consume()
        print(f"Done in {time.time() - started:.0f}s")

        for query in INDEX_QUERIES:
            driver.execute_query(query)
        print("Indexes created (Neo4j fills them in the background)")


if __name__ == "__main__":
    main()
