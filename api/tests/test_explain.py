"""The plain-language explanations are built from templates: check they say the right thing."""

from datetime import UTC, datetime, timedelta

from app.explain import explain, roles

T0 = datetime(2022, 9, 5, 9, 0, tzinfo=UTC)


def pay(tx_id, hours, usd, currency="US Dollar"):
    return tx_id, {
        "timestamp": T0 + timedelta(hours=hours),
        "amount_usd": usd,
        "payment_currency": currency,
    }


def test_fan_in_names_the_target_and_the_spread():
    txs = dict([pay(1, 0, 9000), pay(2, 3, 9500), pay(3, 6, 9800)])
    member = {"pattern": "FAN-IN", "target": "HUB", "senders": ["A", "B", "C"], "tx_ids": [1, 2, 3]}
    [text] = explain(["FAN-IN"], [member], txs)
    assert text.startswith("3 accounts each sent money to HUB within 6 hours")
    assert "$28,300 in all, between $9,000 and $9,800" in text
    assert text.endswith(
        "This matches a fan-in pattern: money from many accounts collected in one."
    )


def test_cycle_counts_hops_currencies_and_what_came_back():
    txs = dict([pay(1, 0, 1000, "Euro"), pay(2, 30, 990, "Yen"), pay(3, 60, 980, "Euro")])
    member = {"pattern": "CYCLE", "accounts": ["S", "X", "Y"], "tx_ids": [1, 2, 3]}
    [text] = explain(["CYCLE"], [member], txs)
    assert "Money left S and came back to it after 3 payments through 2 other accounts" in text
    assert "within 2.5 days, in 2 currencies" in text
    assert "$1,000 went out and $980 came back (98%)" in text


def test_scatter_gather_compares_money_in_and_out():
    # saved as: payments into the middles, then payments out of them
    txs = dict([pay(1, 0, 5000), pay(2, 1, 5000), pay(3, 20, 4900), pay(4, 21, 4800)])
    member = {
        "pattern": "SCATTER-GATHER",
        "source": "S",
        "target": "T",
        "middles": ["M1", "M2"],
        "tx_ids": [1, 2, 3, 4],
    }
    [text] = explain(["SCATTER-GATHER"], [member], txs)
    assert "S split $10,000 across 2 accounts" in text
    assert "$9,700 arrived there (97% of it)" in text


def test_merged_case_says_why_it_is_one_case():
    txs = dict([pay(1, 0, 100), pay(2, 1, 100)])
    members = [
        {"pattern": "FAN-OUT", "source": "S", "receivers": ["A", "B"], "tx_ids": [1, 2]},
        {"pattern": "FAN-IN", "target": "A", "senders": ["S"], "tx_ids": [1]},
    ]
    paragraphs = explain(["FAN-IN", "FAN-OUT"], members, txs)
    assert paragraphs[0].startswith("Several detectors flagged the same money (fan-in, fan-out)")
    assert len(paragraphs) == 3


def test_roles_first_member_wins():
    members = [
        {"pattern": "SCATTER-GATHER", "source": "S", "target": "T", "middles": ["M"]},
        {"pattern": "FAN-IN", "target": "M", "senders": ["S"]},
    ]
    assert roles(members) == {"S": "source", "T": "target", "M": "middle"}


def test_cycle_roles():
    assert roles([{"pattern": "CYCLE", "accounts": ["S", "X"]}]) == {"S": "start", "X": "ring"}
