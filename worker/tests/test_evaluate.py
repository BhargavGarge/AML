from datetime import UTC, datetime

from worker.evaluate import measure

D8 = datetime(2022, 9, 8, tzinfo=UTC)  # a test day
D2 = datetime(2022, 9, 2, tzinfo=UTC)  # a tuning day


def test_measure_counts_only_the_period_and_threshold():
    cases = [
        {"score": 80, "first_seen": D8, "tx_ids": {1, 2}},  # test, hits laundering
        {"score": 20, "first_seen": D8, "tx_ids": {9}},  # test, innocent, low score
        {"score": 90, "first_seen": D2, "tx_ids": {5}},  # tuning: must be ignored
    ]
    attempts = [
        {"pattern": "CYCLE", "first_seen": D8, "tx_ids": {1, 3}},  # caught
        {"pattern": "FAN-IN", "first_seen": D8, "tx_ids": {4}},  # missed
        {"pattern": "STACK", "first_seen": D8, "tx_ids": {7}},  # no detector
    ]
    laundering = {1: D8, 3: D8, 4: D8, 7: D8, 5: D2}

    all_cases = measure(cases, attempts, laundering, "test", 0)
    assert all_cases["alerts"] == 2
    assert all_cases["alerts_per_day"] == 0.5  # 2 alerts over 4 test days
    assert all_cases["precision"] == 0.5
    assert all_cases["recall_targeted"] == 0.5  # CYCLE caught, FAN-IN missed
    assert abs(all_cases["recall_all"] - 1 / 3) < 1e-9
    assert all_cases["payment_recall"] == 0.25  # tx 1 of {1, 3, 4, 7}

    high = measure(cases, attempts, laundering, "test", 50)
    assert high["alerts"] == 1
    assert high["precision"] == 1.0
