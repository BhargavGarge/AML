from datetime import UTC, datetime, timedelta

from worker.run_detection import merge_into_cases
from worker.scoring import score

T0 = datetime(2022, 9, 1, tzinfo=UTC)


def txs_for(ids, hours_apart=1, usd=1000.0):
    return {
        tx: {"timestamp": T0 + timedelta(hours=i * hours_apart), "amount_usd": usd}
        for i, tx in enumerate(ids)
    }


def fan_in(n, hours_apart=1):
    ids = list(range(n))
    c = {"pattern": "FAN-IN", "target": "T", "senders": [f"S{i}" for i in ids], "tx_ids": ids}
    return c, txs_for(ids, hours_apart)


def test_small_fast_fan_in_beats_big_company():
    small, small_txs = fan_in(12)
    big, big_txs = fan_in(80)
    assert score(small, small_txs)[0] > score(big, big_txs)[0]


def test_slow_fan_in_scores_lower():
    fast, fast_txs = fan_in(12, hours_apart=1)
    slow, slow_txs = fan_in(12, hours_apart=8)
    assert score(fast, fast_txs)[0] > score(slow, slow_txs)[0]


def test_long_cycle_beats_short_cycle_and_scores_in_range():
    def cycle(hops):
        ids = list(range(hops))
        c = {"pattern": "CYCLE", "accounts": [f"A{i}" for i in ids], "tx_ids": ids}
        return c, txs_for(ids)

    s10, reasons = score(*cycle(10))
    s3, _ = score(*cycle(3))
    assert 0 <= s3 < s10 <= 100
    assert any("10 payments" in r for r in reasons)


def test_candidates_sharing_a_payment_become_one_case():
    a = {
        "pattern": "FAN-OUT",
        "source": "X",
        "receivers": ["A", "B"],
        "tx_ids": [1, 2],
        "score": 60,
        "reasons": ["r1"],
    }
    b = {
        "pattern": "CYCLE",
        "accounts": ["X", "A", "C"],
        "tx_ids": [2, 3, 4],
        "score": 80,
        "reasons": ["r2"],
    }
    c = {
        "pattern": "FAN-IN",
        "target": "Z",
        "senders": ["Q"],
        "tx_ids": [9],
        "score": 30,
        "reasons": ["r3"],
    }
    cases = merge_into_cases([a, b, c], txs_for([1, 2, 3, 4, 9]))
    assert len(cases) == 2
    merged = max(cases, key=lambda k: len(k["tx_ids"]))
    assert merged["patterns"] == ["CYCLE", "FAN-OUT"]
    assert merged["score"] == 85  # best member 80, plus 5 for a second pattern
    assert merged["tx_ids"] == [1, 2, 3, 4]
