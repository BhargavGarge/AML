"""Phase 3: how good are the cases? Measured against the answer key.

Run from /worker, after run_detection.py:
    uv run --group explore python -m worker.evaluate

The split (decided before tuning, never changed):
  - TUNING days 1-6 Sep: every detector rule and setting was chosen here.
  - TEST days 7-10 Sep: never looked at while tuning. These are the honest numbers.
  The thin tail after 10 Sep (under 1,200 payments) is left out of both.

A case belongs to the period of its first payment; an attempt to the period
of its first payment too.

What we measure, for each score threshold (only cases scoring at least that
are sent to investigators):
  - alerts per day: cases / days in the period. The investigators' workload.
  - precision: share of those cases that contain at least one laundering
    payment (is_laundering = 1). Reading the label is fine HERE: this is the
    exam, not the detector.
  - attempt recall: share of laundering attempts in the answer key with at
    least one payment inside a case. "Did an investigator get pointed at it?"
  - payment recall: share of all laundering payments that are inside a case.

The threshold is chosen on the TUNING days (the lowest score that keeps
alerts under ALERT_BUDGET a day), then reported on the TEST days.

Writes docs/EVALUATION.md and docs/eval_tradeoff.png.
"""

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from neo4j import GraphDatabase

from worker.config import settings

PERIODS = {
    "tuning": (datetime(2022, 9, 1, tzinfo=UTC), datetime(2022, 9, 7, tzinfo=UTC)),
    "test": (datetime(2022, 9, 7, tzinfo=UTC), datetime(2022, 9, 11, tzinfo=UTC)),
}
THRESHOLDS = list(range(0, 100, 10))
ALERT_BUDGET = 25  # alerts per day a small investigation team can work through
TARGETED = ["FAN-IN", "FAN-OUT", "SCATTER-GATHER", "CYCLE"]  # what we built detectors for

DOCS = Path(__file__).resolve().parents[2] / "docs"

LABEL_QUERY = """
MATCH ()-[t:SENT]->()
WHERE t.is_laundering = 1
RETURN t.tx_id AS tx_id, t.timestamp.epochSeconds AS ts
"""

TX_TIME_QUERY = """
UNWIND $ids AS id
MATCH ()-[t:SENT {tx_id: id}]->()
RETURN t.tx_id AS tx_id, t.timestamp.epochSeconds AS ts
"""


def period_of(when: datetime) -> str | None:
    for name, (start, end) in PERIODS.items():
        if start <= when < end:
            return name
    return None


def load() -> tuple[list[dict], list[dict], dict[int, datetime]]:
    with psycopg.connect(settings.postgres_dsn) as conn:
        cases = {
            case_id: {
                "case_id": case_id,
                "score": score,
                "patterns": patterns,
                "first_seen": first_seen,
                "tx_ids": set(),
            }
            for case_id, score, patterns, first_seen in conn.execute(
                "SELECT case_id, score, patterns, first_seen FROM cases"
            )
        }
        for case_id, tx_id in conn.execute("SELECT case_id, tx_id FROM case_transactions"):
            cases[case_id]["tx_ids"].add(tx_id)

        attempts: dict[int, dict] = {}
        for attempt_id, pattern, tx_id in conn.execute(
            """SELECT a.attempt_id, a.pattern_type, t.tx_id
               FROM attempts a JOIN attempt_transactions t USING (attempt_id)"""
        ):
            attempts.setdefault(attempt_id, {"pattern": pattern, "tx_ids": set()})
            attempts[attempt_id]["tx_ids"].add(tx_id)

    with GraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    ) as driver:
        rows, _, _ = driver.execute_query(LABEL_QUERY)
        laundering = {r["tx_id"]: datetime.fromtimestamp(r["ts"], UTC) for r in rows}
        ids = sorted({tx for a in attempts.values() for tx in a["tx_ids"]})
        rows, _, _ = driver.execute_query(TX_TIME_QUERY, ids=ids)
        tx_time = {r["tx_id"]: datetime.fromtimestamp(r["ts"], UTC) for r in rows}

    for a in attempts.values():
        a["first_seen"] = min(tx_time[t] for t in a["tx_ids"])
    return list(cases.values()), list(attempts.values()), laundering


def measure(cases, attempts, laundering, period: str, threshold: int) -> dict:
    start, end = PERIODS[period]
    days = (end - start).days
    alerts = [c for c in cases if period_of(c["first_seen"]) == period and c["score"] >= threshold]
    flagged = set().union(*(c["tx_ids"] for c in alerts)) if alerts else set()
    in_period = [a for a in attempts if period_of(a["first_seen"]) == period]
    l_period = {tx for tx, when in laundering.items() if period_of(when) == period}

    caught = defaultdict(lambda: [0, 0])  # pattern -> [caught, total]
    for a in in_period:
        caught[a["pattern"]][1] += 1
        caught[a["pattern"]][0] += bool(a["tx_ids"] & flagged)

    def recall(patterns):
        got = sum(caught[p][0] for p in patterns)
        total = sum(caught[p][1] for p in patterns)
        return got / total if total else 0.0

    return {
        "threshold": threshold,
        "alerts": len(alerts),
        "alerts_per_day": len(alerts) / days,
        "precision": (sum(bool(c["tx_ids"] & laundering.keys()) for c in alerts) / len(alerts))
        if alerts
        else 0.0,
        "recall_targeted": recall(TARGETED),
        "recall_all": recall(list(caught)),
        "payment_recall": len(flagged & l_period) / len(l_period) if l_period else 0.0,
        "by_pattern": dict(caught),
    }


def chart(test_rows: list[dict], chosen: int, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    blue, ink, ink2, grid = "#257de0", "#191919", "#666666", "#e7e7e7"
    x = [r["alerts_per_day"] for r in test_rows]
    y = [100 * r["recall_targeted"] for r in test_rows]

    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=150)
    ax.plot(
        x,
        y,
        color=blue,
        linewidth=2,
        marker="o",
        markersize=7,
        markeredgecolor="white",
        markeredgewidth=2,
        zorder=3,
    )
    for r, xi, yi in zip(test_rows, x, y, strict=True):
        if r["threshold"] in (0, chosen, 90):
            ax.annotate(
                f"score ≥ {r['threshold']}",
                (xi, yi),
                xytext=(6, 8),
                textcoords="offset points",
                fontsize=8,
                color=ink2,
            )
    c = next(r for r in test_rows if r["threshold"] == chosen)
    ax.scatter(
        [c["alerts_per_day"]],
        [100 * c["recall_targeted"]],
        s=160,
        facecolors="none",
        edgecolors=ink,
        linewidths=1.5,
        zorder=4,
    )

    ax.set_title(
        "Alerts per day vs laundering attempts caught (test days 7-10 Sep)",
        loc="left",
        fontsize=11,
        color=ink,
    )
    ax.set_xlabel("Alerts per day sent to investigators", color=ink2, fontsize=9)
    ax.set_ylabel("Laundering attempts caught (%)", color=ink2, fontsize=9)
    ax.set_ylim(0, 100)
    ax.set_xlim(left=0)
    ax.grid(color=grid, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(grid)
    ax.tick_params(colors=ink2, labelsize=8)
    fig.text(
        0.01,
        0.01,
        "Attempts of the 4 targeted patterns (fan-in, fan-out, scatter-gather, "
        "cycle). Circle: threshold chosen on the tuning days.",
        fontsize=7,
        color=ink2,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def main() -> None:
    cases, attempts, laundering = load()
    rows = {p: [measure(cases, attempts, laundering, p, t) for t in THRESHOLDS] for p in PERIODS}

    within = [r for r in rows["tuning"] if r["alerts_per_day"] <= ALERT_BUDGET]
    chosen = within[0]["threshold"] if within else THRESHOLDS[-1]
    tune = next(r for r in rows["tuning"] if r["threshold"] == chosen)
    test = next(r for r in rows["test"] if r["threshold"] == chosen)

    DOCS.mkdir(exist_ok=True)
    chart(rows["test"], chosen, DOCS / "eval_tradeoff.png")

    n_test_attempts = sum(total for _, total in test["by_pattern"].values())
    lines = [
        "# Evaluation",
        "",
        "Generated by `worker/evaluate.py`. Do not edit by hand: rerun the script.",
        "",
        "## Headline",
        "",
        f"**On the held-back test days, the system catches {pct(test['recall_targeted'])} of "
        f"laundering attempts of the four patterns it targets, at "
        f"{test['alerts_per_day']:.0f} alerts per day, and "
        f"{pct(test['precision'])} of those alerts contain laundering.**",
        "",
        f"The threshold (score ≥ {chosen}) was chosen on the tuning days as the lowest score "
        f"that keeps alerts under {ALERT_BUDGET} a day. Across all eight pattern types in the "
        f"answer key, including the four with no detector yet, it catches "
        f"{pct(test['recall_all'])} of attempts.",
        "",
        "![Trade-off between alerts per day and attempts caught](eval_tradeoff.png)",
        "",
        "## Method",
        "",
        "- **Split:** tuning days 1-6 Sep (every rule and setting was chosen here), "
        "test days 7-10 Sep (never looked at while tuning). Detection windows never cross 7 Sep.",
        "- **Detectors never read `is_laundering`.** Only this evaluation does.",
        "- **Attempt caught:** at least one of its payments is inside a case.",
        "- **Precision:** share of cases containing at least one laundering payment.",
        "",
        f"## Tuning vs test, at score ≥ {chosen}",
        "",
        "| | Tuning (1-6 Sep) | Test (7-10 Sep) |",
        "|---|---|---|",
        f"| Alerts per day | {tune['alerts_per_day']:.1f} | {test['alerts_per_day']:.1f} |",
        f"| Precision | {pct(tune['precision'])} | {pct(test['precision'])} |",
        f"| Attempts caught, 4 targeted patterns | {pct(tune['recall_targeted'])} | "
        f"{pct(test['recall_targeted'])} |",
        f"| Attempts caught, all 8 patterns | {pct(tune['recall_all'])} | "
        f"{pct(test['recall_all'])} |",
        f"| Laundering payments inside a case | {pct(tune['payment_recall'])} | "
        f"{pct(test['payment_recall'])} |",
        "",
        f"## Test days by pattern, at score ≥ {chosen}",
        "",
        "| Pattern | Attempts | Caught |",
        "|---|---|---|",
    ]
    for p, (got, total) in sorted(test["by_pattern"].items()):
        mark = "" if p in TARGETED else " (no detector yet)"
        lines.append(f"| {p}{mark} | {total} | {got} ({pct(got / total)}) |")
    lines += [
        "",
        "## Every threshold, test days",
        "",
        "| Score ≥ | Alerts/day | Precision | Attempts caught (4 patterns) | Payments in a case |",
        "|---|---|---|---|---|",
    ]
    for r in rows["test"]:
        lines.append(
            f"| {r['threshold']} | {r['alerts_per_day']:.1f} | {pct(r['precision'])} | "
            f"{pct(r['recall_targeted'])} | {pct(r['payment_recall'])} |"
        )
    lines += [
        "",
        "## Known limits",
        "",
        "- The dataset is simulated (IBM AMLworld). Numbers on real bank data would differ.",
        "- Four pattern types (bipartite, gather-scatter, random, stack) have no detector yet.",
        f"- Small sample: {test['alerts']} test alerts and {n_test_attempts}"
        " test attempts, so one case more or less moves precision and recall by several points.",
        "- The fan-in detector adds no value yet: its alerts fall below the threshold, and even "
        "at score ≥ 0 its ~130 alerts a day catch no extra test attempts. It needs a better "
        "signal before it is worth an investigator's time.",
        "- 2-payment cycles (A → B → A) are left out on purpose: on the tuning days about "
        "1 in 50 was laundering.",
        "- The answer key lists 3,209 of the 5,177 laundering payments, so attempt recall "
        "only covers those attempts. Payment recall and precision use every label.",
        "",
    ]
    (DOCS / "EVALUATION.md").write_text("\n".join(lines), encoding="utf-8")

    # The same numbers for the web app's metrics page (served by the API).
    summary = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "threshold": chosen,
        "alert_budget": ALERT_BUDGET,
        "periods": {
            p: [s.date().isoformat(), e.date().isoformat()] for p, (s, e) in PERIODS.items()
        },
        "targeted_patterns": sorted(TARGETED),
        "tuning": tune,
        "test": test,
        "test_by_threshold": rows["test"],
        "known_limits": lines[lines.index("## Known limits") + 2 : -1],
    }
    (DOCS / "evaluation.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"Chosen threshold (tuning days): score >= {chosen}")
    print(f"{'':>8} {'alerts/day':>10} {'precision':>10} {'caught(4)':>10} {'caught(8)':>10}")
    for name, r in (("tuning", tune), ("test", test)):
        print(
            f"{name:>8} {r['alerts_per_day']:>10.1f} {pct(r['precision']):>10} "
            f"{pct(r['recall_targeted']):>10} {pct(r['recall_all']):>10}"
        )
    print(f"\nWrote {DOCS / 'EVALUATION.md'}, evaluation.json and {DOCS / 'eval_tradeoff.png'}")


if __name__ == "__main__":
    main()
