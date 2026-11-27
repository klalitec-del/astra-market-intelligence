import pytest

from app.analysis.liquidity_pools import (
    detect_equal_liquidity_pools,
)


def make_candles(count):
    return [
        {
            "timestamp": f"2026-01-01T00:{index:02d}:00",
            "open": 95,
            "high": 98,
            "low": 92,
            "close": 95,
        }
        for index in range(count)
    ]


def make_swing(swing_type, index, price, confirmed_at):
    return {
        "type": swing_type,
        "index": index,
        "confirmed_at_index": confirmed_at,
        "timestamp": f"2026-01-01T00:{index:02d}:00",
        "price": price,
    }


def test_detects_equal_highs():
    candles = make_candles(10)

    swings = [
        make_swing("swing_high", 1, 100.00, 3),
        make_swing("swing_high", 4, 100.02, 6),
    ]

    result = detect_equal_liquidity_pools(candles, swings)

    assert len(result["equal_highs"]) == 1
    assert result["equal_lows"] == []

    pool = result["equal_highs"][0]

    assert pool["swing_count"] == 2
    assert pool["price"] == pytest.approx(100.01)
    assert pool["lower_bound"] == 100.00
    assert pool["upper_bound"] == 100.02
    assert pool["confirmed_at_index"] == 6
    assert pool["status"] == "active"


def test_detects_equal_lows():
    candles = make_candles(10)

    swings = [
        make_swing("swing_low", 1, 90.00, 3),
        make_swing("swing_low", 4, 90.02, 6),
    ]

    result = detect_equal_liquidity_pools(candles, swings)

    assert len(result["equal_lows"]) == 1
    assert result["equal_highs"] == []

    pool = result["equal_lows"][0]

    assert pool["swing_count"] == 2
    assert pool["price"] == pytest.approx(90.01)
    assert pool["status"] == "active"


def test_does_not_cluster_swings_outside_tolerance():
    candles = make_candles(10)

    swings = [
        make_swing("swing_high", 1, 100.00, 3),
        make_swing("swing_high", 4, 100.10, 6),
    ]

    result = detect_equal_liquidity_pools(candles, swings)

    assert result["equal_highs"] == []


def test_does_not_use_pool_before_latest_swing_confirmation():
    candles = make_candles(10)

    # This candle trades above the pool on the second swing's
    # confirmation candle. It must not count as a pool sweep.
    candles[6]["high"] = 101
    candles[6]["close"] = 100.01

    swings = [
        make_swing("swing_high", 1, 100.00, 3),
        make_swing("swing_high", 4, 100.02, 6),
    ]

    result = detect_equal_liquidity_pools(candles, swings)

    pool = result["equal_highs"][0]

    assert pool["status"] == "active"
    assert pool["swept_at_index"] is None


def test_records_sweep_then_break():
    candles = make_candles(10)

    # Sweep after pool confirmation.
    candles[7]["high"] = 100.05
    candles[7]["close"] = 99.99

    # A later candle closes above the pool.
    candles[8]["high"] = 100.20
    candles[8]["close"] = 100.10

    swings = [
        make_swing("swing_high", 1, 100.00, 3),
        make_swing("swing_high", 4, 100.02, 6),
    ]

    result = detect_equal_liquidity_pools(candles, swings)

    pool = result["equal_highs"][0]

    assert pool["status"] == "broken"
    assert pool["swept_at_index"] == 7
    assert pool["broken_at_index"] == 8


def test_records_equal_low_sweep():
    candles = make_candles(10)

    candles[7]["low"] = 89.95
    candles[7]["close"] = 90.03

    swings = [
        make_swing("swing_low", 1, 90.00, 3),
        make_swing("swing_low", 4, 90.02, 6),
    ]

    result = detect_equal_liquidity_pools(candles, swings)

    pool = result["equal_lows"][0]

    assert pool["status"] == "swept"
    assert pool["swept_at_index"] == 7
    assert pool["broken_at_index"] is None


@pytest.mark.parametrize("tolerance", [0, -0.1, float("inf"), float("nan"), True])
def test_rejects_invalid_tolerance(tolerance):
    with pytest.raises(ValueError):
        detect_equal_liquidity_pools(
            make_candles(10),
            [],
            tolerance_pct=tolerance,
        )


def test_rejects_invalid_swing_type():
    candles = make_candles(10)

    swings = [
        make_swing("invalid", 1, 100, 3),
    ]

    with pytest.raises(ValueError):
        detect_equal_liquidity_pools(candles, swings)


def test_rejects_swing_confirmation_outside_candle_data():
    candles = make_candles(5)

    swings = [
        make_swing("swing_high", 1, 100, 6),
    ]

    with pytest.raises(ValueError):
        detect_equal_liquidity_pools(candles, swings)


def test_records_multiple_sweeps_of_the_same_pool():
    candles = make_candles(10)

    candles[7]["high"] = 100.05
    candles[7]["close"] = 99.99

    candles[8]["high"] = 100.08
    candles[8]["close"] = 100.00

    swings = [
        make_swing("swing_high", 1, 100.00, 3),
        make_swing("swing_high", 4, 100.02, 6),
    ]

    result = detect_equal_liquidity_pools(candles, swings)
    pool = result["equal_highs"][0]

    assert pool["status"] == "swept"
    assert pool["swept_at_index"] == 7
    assert len(pool["sweep_events"]) == 2
    assert pool["sweep_events"][0]["index"] == 7
    assert pool["sweep_events"][1]["index"] == 8
