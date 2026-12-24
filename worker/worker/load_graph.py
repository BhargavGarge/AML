"""Loads HI-Small_Trans.csv into Neo4j as (:Account)-[:SENT]->(:Account).

Run from /worker:  uv run python -m worker.load_graph

The CSV is read in chunks of BATCH_SIZE rows, so only one chunk is in memory at a time.
"""

import time
from collections.abc import Iterator

import pandas as pd
from neo4j import GraphDatabase

from worker.config import settings

CSV = f"{settings.data_dir}/HI-Small_Trans.csv"
COLS = [
    "timestamp", "from_bank", "from_account", "to_bank", "to_account",
    "amount_received", "receiving_currency", "amount_paid",
    "payment_currency", "payment_format", "is_laundering",
]  # fmt: skip
TOTAL_ROWS = 5_078_345  # only used for the progress display
BATCH_SIZE = 10_000

# True  = only the 5,177 laundering rows (seconds).
# False = all 5 million rows (several minutes).
LAUNDERING_ONLY = False


QUERY = """
UNWIND $rows AS row

MERGE (s:Account {id: row.from_id})
  ON CREATE SET s.bank = row.from_bank, s.account = row.from_account

MERGE (r:Account {id: row.to_id})
  ON CREATE SET r.bank = row.to_bank, r.account = row.to_account

// CREATE, not MERGE: two identical-looking payments are still two payments.
CREATE (s)-[:SENT {
    tx_id:              row.tx_id,
    timestamp:          datetime(row.timestamp),
    amount_paid:        row.amount_paid,
    payment_currency:   row.payment_currency,
    amount_received:    row.amount_received,
    receiving_currency: row.receiving_currency,
    format:             row.payment_format,
    is_laundering:      row.is_laundering
}]->(r)
"""


def read_chunks() -> Iterator[pd.DataFrame]:
    """Yields the CSV one chunk at a time instead of loading all 5M rows at once."""
    reader = pd.read_csv(
        CSV,
        header=0,
        names=COLS,
        dtype={"from_bank": str, "from_account": str, "to_bank": str, "to_account": str},
        # NEW BLANK A: how many rows per chunk? Use the constant defined at the top.
        chunksize=BATCH_SIZE,
    )

    for chunk in reader:
        # Row numbers keep counting across chunks (0-9,999, then 10,000-19,999, ...),
        # so every row still gets the same tx_id as before.
        chunk["tx_id"] = chunk.index

        chunk["from_id"] = chunk["from_bank"] + "_" + chunk["from_account"]
        chunk["to_id"] = chunk["to_bank"] + "_" + chunk["to_account"]

        chunk["timestamp"] = pd.to_datetime(
            chunk["timestamp"], format="%Y/%m/%d %H:%M"
        ).dt.strftime("%Y-%m-%dT%H:%M:%S")

        if LAUNDERING_ONLY:
            chunk = chunk[chunk["is_laundering"] == 1]

        # "yield" hands this one chunk to the caller, then pauses here until the next is asked for.
        yield chunk


def load() -> None:
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        start = time.time()
        done = 0

        # NEW BLANK B: loop over the chunks. Which function gives them to us?
        for chunk in read_chunks():
            if len(chunk) == 0:  # can happen with LAUNDERING_ONLY
                continue

            driver.execute_query(QUERY, rows=chunk.to_dict("records"))

            done += len(chunk)
            print(f"{done:>9,} rows loaded   {time.time() - start:7.1f}s")


if __name__ == "__main__":
    print(f"Loading {'laundering rows' if LAUNDERING_ONLY else f'{TOTAL_ROWS:,} rows'} ...")
    load()
    print("Done.")
