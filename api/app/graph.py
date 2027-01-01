"""Look up a case's payments in Neo4j and shape them for the UI.

Postgres only knows a case's tx_ids. The money itself (who paid whom, when,
how much) lives in the graph, reached through the sent_tx_id index.

Never returns is_laundering: investigators, like the detectors, don't get the
answer key.
"""

from app.db import neo4j
from app.explain import roles

TX_QUERY = """
UNWIND $ids AS id
MATCH (a:Account)-[t:SENT {tx_id: id}]->(b:Account)
RETURN t.tx_id AS tx_id, a.id AS from_account, a.bank AS from_bank,
       b.id AS to_account, b.bank AS to_bank, t.timestamp AS timestamp,
       t.amount_paid AS amount_paid, t.payment_currency AS payment_currency,
       t.amount_received AS amount_received, t.receiving_currency AS receiving_currency,
       t.format AS format, t.amount_usd AS amount_usd
"""


def transactions(tx_ids: list[int]) -> dict[int, dict]:
    """tx_id -> payment details."""
    records, _, _ = neo4j().execute_query(TX_QUERY, ids=list(tx_ids))
    found = {}
    for r in records:
        row = r.data()
        row["timestamp"] = row["timestamp"].to_native()
        found[row["tx_id"]] = row
    return found


def timeline(txs: dict[int, dict]) -> list[dict]:
    """Payments in the order they happened."""
    return sorted(txs.values(), key=lambda t: (t["timestamp"], t["tx_id"]))


def subgraph(members: list[dict], txs: dict[int, dict]) -> dict:
    """Only the case's accounts and payments, each account with its role."""
    role = roles(members)
    banks = {}
    for t in txs.values():
        banks[t["from_account"]] = t["from_bank"]
        banks[t["to_account"]] = t["to_bank"]
    nodes = [{"id": a, "bank": b, "role": role.get(a, "middle")} for a, b in banks.items()]
    edges = [
        {
            "tx_id": t["tx_id"],
            "source": t["from_account"],
            "target": t["to_account"],
            "timestamp": t["timestamp"],
            "amount_usd": t["amount_usd"],
            "amount_paid": t["amount_paid"],
            "payment_currency": t["payment_currency"],
        }
        for t in timeline(txs)
    ]
    return {"nodes": nodes, "edges": edges}
