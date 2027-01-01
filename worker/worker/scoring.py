"""Phase 2 step 7: give each detector candidate a 0-100 score and plain reasons.

Rule-based on purpose: every point of the score comes from a signal an
investigator can check, and each signal adds one sentence to `reasons`.

Each signal is a number from 0 (not suspicious) to 1 (very suspicious).
The signals' weighted average (0-100) adjusts a base that comes from how
reliable each pattern was on the tuning days (PRIOR, below).

Signals come from what we saw on the tuning days (1-4 Sep):
  - FAN-IN: real fan-ins are SMALL (10-20 senders). The big ones (60-90
    senders) were innocent companies, so the score goes DOWN with size.
  - All patterns: laundering happens fast. The shorter the time span of the
    payments, the higher the score.
  - SCATTER-GATHER and CYCLE: the money keeps its size as it moves on.
  - CYCLE: every cycle of 5 or more payments was real.

Never reads is_laundering: the answer key is only used in Phase 3.
"""

from datetime import datetime


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _span_days(times: list[datetime]) -> float:
    return (max(times) - min(times)).total_seconds() / 86400


def _tightness(times: list[datetime], max_days: float) -> float:
    """1 when all payments happen at once, 0 when they spread over max_days."""
    return _clamp(1 - _span_days(times) / max_days)


def _combine(signals: list[tuple[float, float]]) -> int:
    """Weighted average of (weight, signal) pairs, as a 0-100 integer."""
    total = sum(w for w, _ in signals)
    return round(100 * sum(w * s for w, s in signals) / total)


def score_fan_in(c: dict, txs: dict[int, dict]) -> tuple[int, list[str]]:
    n = len(c["senders"])
    times = [txs[t]["timestamp"] for t in c["tx_ids"]]
    size = 1.0 if n <= 20 else _clamp(1 - (n - 20) / 40)
    tight = _tightness(times, 4)
    reasons = [
        f"{n} accounts each paid {c['target']} once, and never otherwise",
        f"all within {_span_days(times):.1f} days",
    ]
    if n > 30:
        reasons.append(f"{n} senders is large: more typical of a business than of a fan-in")
    return _combine([(0.6, size), (0.4, tight)]), reasons


def score_fan_out(c: dict, txs: dict[int, dict]) -> tuple[int, list[str]]:
    n = len(c["receivers"])
    times = [txs[t]["timestamp"] for t in c["tx_ids"]]
    size = _clamp(n / 20)
    tight = _tightness(times, 4)
    reasons = [
        f"{c['source']} paid {n} accounts it has never paid otherwise",
        f"all within {_span_days(times):.1f} days",
    ]
    return _combine([(0.5, size), (0.5, tight)]), reasons


def score_scatter_gather(c: dict, txs: dict[int, dict]) -> tuple[int, list[str]]:
    m = len(c["middles"])
    times = [txs[t]["timestamp"] for t in c["tx_ids"]]
    usd = [txs[t]["amount_usd"] for t in c["tx_ids"]]
    half = len(usd) // 2  # tx_ids = all payments in, then all payments out
    kept = sum(usd[half:]) / sum(usd[:half]) if sum(usd[:half]) else 0
    middles = _clamp(m / 7)
    same_size = _clamp(1 - abs(kept - 1) / 0.25)
    tight = _tightness(times, 8)
    reasons = [
        f"{c['source']} split money across {m} accounts, which all passed it on to {c['target']}",
        f"{kept:.0%} of the money arrived at the end, in USD",
        f"within {_span_days(times):.1f} days",
    ]
    return _combine([(0.4, middles), (0.3, same_size), (0.3, tight)]), reasons


def score_cycle(c: dict, txs: dict[int, dict]) -> tuple[int, list[str]]:
    hops = len(c["tx_ids"])
    times = [txs[t]["timestamp"] for t in c["tx_ids"]]
    usd = [txs[t]["amount_usd"] for t in c["tx_ids"]]
    kept = usd[-1] / usd[0] if usd[0] else 0
    length = {3: 0.4, 4: 0.7}.get(hops, 1.0)
    same_size = _clamp(1 - abs(kept - 1) / 0.3)
    tight = _tightness(times, 5)
    reasons = [
        f"money left {c['accounts'][0]} and came back after {hops} payments",
        f"{kept:.0%} of the amount came back, in USD",
        f"within {_span_days(times):.1f} days",
    ]
    return _combine([(0.5, length), (0.25, same_size), (0.25, tight)]), reasons


SCORERS = {
    "FAN-IN": score_fan_in,
    "FAN-OUT": score_fan_out,
    "SCATTER-GATHER": score_scatter_gather,
    "CYCLE": score_cycle,
}


# How often each pattern's candidates were real on the TUNING days (1-6 Sep),
# measured with the answer key in Phase 3. It is the base of the score: the
# signals above only move a candidate up or down within its pattern.
# (Fan-in makes most alerts but is rarely right; nothing we measured separates
# its real cases from innocent businesses, so it stays at the bottom.)
PRIOR = {
    "SCATTER-GATHER": (95, "13 of 13"),
    "CYCLE": (90, "20 of 23"),
    "CYCLE-3": (45, "3 of 8"),  # 3-payment cycles only
    "FAN-OUT": (50, "6 of 19"),
    "FAN-IN": (20, "42 of 800"),
}


def score(c: dict, txs: dict[int, dict]) -> tuple[int, list[str]]:
    """Score one candidate. txs maps tx_id -> {timestamp, amount_usd}."""
    signals, reasons = SCORERS[c["pattern"]](c, txs)
    key = "CYCLE-3" if c["pattern"] == "CYCLE" and len(c["tx_ids"]) == 3 else c["pattern"]
    base, record = PRIOR[key]
    reasons.append(f"alerts like this were laundering {record} times on the tuning days")
    return round(base * (0.75 + 0.25 * signals / 100)), reasons


MULTI_PATTERN_BONUS = 5  # per extra pattern: all 5 such cases were real on the tuning days


def accounts_of(c: dict) -> list[str]:
    """All accounts a candidate involves, in a stable order."""
    if c["pattern"] == "FAN-IN":
        found = [c["target"], *c["senders"]]
    elif c["pattern"] == "FAN-OUT":
        found = [c["source"], *c["receivers"]]
    elif c["pattern"] == "SCATTER-GATHER":
        found = [c["source"], *c["middles"], c["target"]]
    else:
        found = list(c["accounts"])
    return list(dict.fromkeys(found))
