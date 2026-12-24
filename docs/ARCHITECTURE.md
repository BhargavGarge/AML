# Architecture

<!--
Write this yourself, in your own words (Phase 0 task).
Cover at least:
- The diagram: Next.js → FastAPI → Postgres + Neo4j, and the detection worker as the only bridge.
- Why two databases: what Neo4j is good at, what Postgres is good at.
- What the worker does: pattern queries → scores → cases.
- One open question you don't know the answer to yet.
-->

## Graph model (Neo4j)

Every payment in the dataset becomes an arrow between two accounts.

```
(:Account {id, bank, account})  -[:SENT {...}]->  (:Account {id, bank, account})
```

### Nodes: `Account`

| Property  | Example          | Notes                                  |
|-----------|------------------|----------------------------------------|
| `id`      | `010_8000EBD30`  | bank + `_` + account. Unique (constraint `account_id`) |
| `bank`    | `010`            | Kept as text so leading zeros survive  |
| `account` | `8000EBD30`      |                                        |

### Relationships: `SENT` (one per payment)

| Property             | Example               | Notes                                   |
|----------------------|-----------------------|-----------------------------------------|
| `tx_id`              | `123456`              | Row number in `HI-Small_Trans.csv`      |
| `timestamp`          | `2022-09-01T00:20`    | Neo4j `datetime`, so it can be compared and sorted |
| `amount_paid`        | `3697.34`             | In `payment_currency`                   |
| `payment_currency`   | `US Dollar`           |                                         |
| `amount_received`    | `3697.34`             | In `receiving_currency`                 |
| `receiving_currency` | `US Dollar`           |                                         |
| `format`             | `ACH`                 | ACH, Cheque, Credit Card, Wire, ...     |
| `is_laundering`      | `0` / `1`             | Label, used **only** for evaluation, never by detectors |

### Decisions and why

1. **Account ID = bank + account.** Some account numbers exist at more than one bank
   (515,088 accounts by bank + account vs 515,080 by number alone). Using the number alone
   would merge different customers into one node and create fake patterns.
2. **Payments use `CREATE`, accounts use `MERGE`.** An account is one thing that appears in
   many payments, so it is found or created once. Two payments can look identical but are
   still two payments, so each one always becomes a new arrow.
3. **`tx_id` = CSV row number, assigned before any filtering.** The CSV has no ID column.
   Numbering before filtering means a payment keeps the same ID in the sample and the full
   load, so Postgres cases and the patterns file can point at it.
4. **Keep both amounts and both currencies.** For the 98.6% of payments in one currency they
   are identical (0 mismatches), but the 1.4% that change currency need both. The duplication
   is cheap and keeps every query simple.
5. **Self-transfers (A → A) are loaded but ignored by detectors.** They are 11.6% of payments,
   and only 11 of 591,212 are laundering.
6. **Uniqueness constraint created before loading.** It also builds an index, so each
   `MERGE` finds an existing account instantly instead of scanning every account.
7. **Loading is streamed in batches of 10,000.** The CSV is read in chunks and each chunk is
   sent in one `UNWIND` query. This keeps memory low (a full in-memory load ran out of RAM)
   and avoids one database round trip per payment.

### Known limits

- Amounts are in **15 different currencies**. Comparing amounts across a pattern (for example
  a cycle that hops Yuan → Rupee → Euro) needs conversion to USD first. Planned for Phase 2,
  using exchange rates derived from the dataset's own cross-currency payments.
- The last days (11–18 Sep) are a thin tail that is ~59% laundering. They stay in the graph
  so patterns can complete, but need care in evaluation (Phase 3).
