"""Every case explains itself (Phase 5.1): plain-language reasons from templates.

No LLM on purpose: a template filled with the case's own numbers is fast,
predictable and always accurate, which is what a regulator expects.

Input: the case's `members` (one per detector candidate, saved by the worker)
and its payments (looked up in Neo4j, see graph.py).
"""

from datetime import datetime

# Role of each account in the picture. A cycle has no source or target: money
# goes round, so its accounts are "ring" and the account it starts from "start".
SOURCE, MIDDLE, TARGET, START, RING = "source", "middle", "target", "start", "ring"

PATTERN_NAMES = {
    "FAN-IN": "fan-in",
    "FAN-OUT": "fan-out",
    "SCATTER-GATHER": "scatter-gather",
    "CYCLE": "cycle",
}

WHY_IT_MATTERS = {
    "FAN-IN": "money from many accounts collected in one",
    "FAN-OUT": "money split across many accounts so it is harder to follow",
    "SCATTER-GATHER": "money split up and then brought back together, a common way to "
    "break the trail",
    "CYCLE": "money moved in a circle, so it looks like it came from somewhere else",
}


def usd(x: float) -> str:
    return f"${x:,.0f}"


def span(times: list[datetime]) -> str:
    hours = (max(times) - min(times)).total_seconds() / 3600
    if hours < 1:
        return f"{max(1, round(hours * 60))} minutes"
    if hours < 48:
        return f"{hours:.0f} hours" if hours >= 2 else "an hour"
    return f"{hours / 24:.1f} days"


def roles(members: list[dict]) -> dict[str, str]:
    """account id -> role. Members come best score first, and the first role given wins."""
    found: dict[str, str] = {}

    def give(account: str, role: str) -> None:
        found.setdefault(account, role)

    for m in members:
        p = m["pattern"]
        if p == "FAN-IN":
            give(m["target"], TARGET)
            for a in m["senders"]:
                give(a, SOURCE)
        elif p == "FAN-OUT":
            give(m["source"], SOURCE)
            for a in m["receivers"]:
                give(a, TARGET)
        elif p == "SCATTER-GATHER":
            give(m["source"], SOURCE)
            give(m["target"], TARGET)
            for a in m["middles"]:
                give(a, MIDDLE)
        else:  # CYCLE
            give(m["accounts"][0], START)
            for a in m["accounts"][1:]:
                give(a, RING)
    return found


def explain_member(m: dict, txs: dict[int, dict]) -> str:
    own = [txs[t] for t in m["tx_ids"] if t in txs]
    if not own:
        return f"This matches a {PATTERN_NAMES[m['pattern']]} pattern."
    times = [t["timestamp"] for t in own]
    amounts = [t["amount_usd"] for t in own]
    p = m["pattern"]
    ending = f"This matches a {PATTERN_NAMES[p]} pattern: {WHY_IT_MATTERS[p]}."

    if p == "FAN-IN":
        n = len(m["senders"])
        return (
            f"{n} accounts each sent money to {m['target']} within {span(times)}: "
            f"{usd(sum(amounts))} in all, between {usd(min(amounts))} and {usd(max(amounts))} "
            f"per payment. None of these senders paid {m['target']} at any other time. {ending}"
        )
    if p == "FAN-OUT":
        n = len(m["receivers"])
        return (
            f"{m['source']} sent money to {n} accounts within {span(times)}: "
            f"{usd(sum(amounts))} in all, between {usd(min(amounts))} and {usd(max(amounts))} "
            f"per payment. It paid none of them at any other time. {ending}"
        )
    if p == "SCATTER-GATHER":
        half = len(m["tx_ids"]) // 2  # saved as: all payments in, then all payments out
        sent = sum(txs[t]["amount_usd"] for t in m["tx_ids"][:half] if t in txs)
        arrived = sum(txs[t]["amount_usd"] for t in m["tx_ids"][half:] if t in txs)
        kept = f" ({arrived / sent:.0%} of it)" if sent else ""
        return (
            f"{m['source']} split {usd(sent)} across {len(m['middles'])} accounts, and "
            f"every one of them passed the money on to {m['target']}. Within {span(times)}, "
            f"{usd(arrived)} arrived there{kept}. {ending}"
        )
    # CYCLE: tx_ids are in the order the money moved
    hops = len(m["tx_ids"])
    currencies = {t["payment_currency"] for t in own}
    money = f"{usd(amounts[0])} went out and {usd(amounts[-1])} came back"
    if amounts[0]:
        money += f" ({amounts[-1] / amounts[0]:.0%})"
    switched = f", in {len(currencies)} currencies" if len(currencies) > 1 else ""
    return (
        f"Money left {m['accounts'][0]} and came back to it after {hops} payments through "
        f"{hops - 1} other accounts, within {span(times)}{switched}. {money}. {ending}"
    )


MAX_PARAGRAPHS = 4


def explain(patterns: list[str], members: list[dict], txs: dict[int, dict]) -> list[str]:
    """A few short paragraphs, most suspicious pattern first."""
    paragraphs = [explain_member(m, txs) for m in members[:MAX_PARAGRAPHS]]
    if len(members) > MAX_PARAGRAPHS:
        paragraphs.append(f"…and {len(members) - MAX_PARAGRAPHS} more overlapping detections.")
    if len(patterns) > 1:
        names = ", ".join(PATTERN_NAMES[p] for p in patterns)
        paragraphs.insert(
            0,
            f"Several detectors flagged the same money ({names}). They share payments, so "
            "they are one case. Cases that match more than one pattern were laundering every "
            "time on the tuning days.",
        )
    return paragraphs
