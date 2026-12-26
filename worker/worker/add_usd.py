"""Adds amount_usd to every payment in Neo4j, using exchange rates from the data itself.

Run from /worker:  uv run python -m worker.add_usd

Why: scatter-gather and cycle detectors compare amounts across payments, but
payments are in 15 currencies (a cycle can switch currency at every hop).

How:
  1. Rates: for payments sent in US Dollars and received in another currency,
     amount_received / amount_paid = how many units of that currency 1 USD buys.
     The simulator's rates barely move, so we take the median per currency.
  2. Write amount_usd = amount_paid converted to USD, on all 5 million payments,
     in batches so Neo4j's memory stays small.
Running it again simply overwrites amount_usd with the same values.
"""

import time

from neo4j import GraphDatabase

from worker.config import settings

RATE_QUERY = """
MATCH ()-[t:SENT]->()
WHERE t.payment_currency = 'US Dollar' AND t.receiving_currency <> 'US Dollar'
WITH t.receiving_currency AS currency, t.amount_received / t.amount_paid AS rate
// BLANK 1: percentileCont(x, p) gives the value p of the way up the sorted list.
// Which p gives the median?
RETURN currency, percentileCont(rate, 0.5) AS units_per_usd, count(*) AS payments
"""

# :auto lets Neo4j commit every batch on its own (a must for 5 million rows).
WRITE_QUERY = """
MATCH ()-[t:SENT]->()
CALL (t) {
  // BLANK 2: units_per_usd is how many units of the currency 1 USD buys
  // (e.g. 105 Yen). To turn 1,050 Yen into dollars, do you multiply or divide?
  SET t.amount_usd = t.amount_paid / $rates[t.payment_currency]
} IN TRANSACTIONS OF 50000 ROWS
"""


def main() -> None:
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        records, _, _ = driver.execute_query(RATE_QUERY)
        rates = {r["currency"]: r["units_per_usd"] for r in records}
        rates["US Dollar"] = 1.0

        print("1 USD buys:")
        for currency, rate in sorted(rates.items()):
            print(f"  {currency:<18} {rate:>14.6f}")

        print("\nWriting amount_usd on all payments (a few minutes) ...")
        started = time.time()
        # IN TRANSACTIONS needs an auto-commit session, not execute_query.
        with driver.session() as session:
            session.run(WRITE_QUERY, rates=rates).consume()
        print(f"Done in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main()
