import pytest

from app.analysis.supply_demand import analyze_supply_demand


def candle(timestamp, open_price, high, low, close):
    return {
        "timestamp": timestamp,
        "open": open_price,
        "high": high,
        "low": low,
        "close": close,
    }


def bullish_candles():
    return [
        candle(0, 9, 11, 9, 11),
        candle(1, 9, 11, 9, 11),
        candle(2, 10, 11, 9, 10.2),
        candle(3, 10, 13, 10, 13),
    ]


def bearish_candles():
    return [
        candle(0, 11, 11, 9, 9),
        candle(1, 11, 11, 9, 9),
        candle(2, 10, 11, 9, 9.8),
        candle(3, 10, 10, 7, 7),
    ]


def test_detects_bullish_demand_zone():
    result = analyze_supply_demand(
        bullish_candles(),
        atr_period=2,
    )

    assert result["total_zones"] >= 1

    zone = result["demand_zones"][0]

    assert zone["type"] == "demand"
    assert zone["zone_low"] == pytest.approx(9)
    assert zone["zone_high"] == pytest.approx(11)
    assert zone["confirmation_index"] == 3
    assert zone["status"] == "fresh"


def test_detects_bearish_supply_zone():
    result = analyze_supply_demand(
        bearish_candles(),
        atr_period=2,
    )

    assert result["total_zones"] >= 1

    zone = result["supply_zones"][0]

    assert zone["type"] == "supply"
    assert zone["zone_low"] == pytest.approx(9)
    assert zone["zone_high"] == pytest.approx(11)
    assert zone["confirmation_index"] == 3
    assert zone["status"] == "fresh"


def test_rejects_weak_displacement():
    candles = bullish_candles()
    candles[3] = candle(3, 10, 11.5, 10, 11.5)

    result = analyze_supply_demand(
        candles,
        atr_period=2,
    )

    assert result["total_zones"] == 0


def test_tracks_demand_zone_mitigation():
    candles = bullish_candles()
    candles.append(candle(4, 12, 12.5, 10, 10.5))

    result = analyze_supply_demand(
        candles,
        atr_period=2,
    )

    zone = result["demand_zones"][0]

    assert zone["status"] == "mitigated"
    assert zone["mitigated_index"] == 4
    assert zone["retest_count"] == 1


def test_tracks_demand_zone_invalidation():
    candles = bullish_candles()
    candles.append(candle(4, 10, 10.5, 8, 8.5))

    result = analyze_supply_demand(
        candles,
        atr_period=2,
    )

    zone = result["demand_zones"][0]

    assert zone["status"] == "invalidated"
    assert zone["invalidation_index"] == 4


def test_invalidation_takes_priority_over_mitigation():
    candles = bullish_candles()
    candles.append(candle(4, 10, 10.5, 8, 8.5))

    result = analyze_supply_demand(
        candles,
        atr_period=2,
    )

    zone = result["demand_zones"][0]

    assert zone["status"] == "invalidated"
    assert zone["mitigated_index"] is None


def test_does_not_track_lifecycle_before_confirmation():
    candles = bullish_candles()

    result = analyze_supply_demand(
        candles,
        atr_period=2,
    )

    zone = result["demand_zones"][0]

    assert zone["confirmation_index"] == 3
    assert zone["status"] == "fresh"
    assert zone["mitigated_index"] is None
    assert zone["invalidation_index"] is None


def test_tracks_multiple_retest_episodes():
    candles = bullish_candles()
    candles.extend([
        candle(4, 12, 12.5, 10, 10.5),
        candle(5, 12, 13, 12, 12.5),
        candle(6, 12, 12.5, 10, 10.5),
    ])

    result = analyze_supply_demand(
        candles,
        atr_period=2,
    )

    zone = result["demand_zones"][0]

    assert zone["status"] == "mitigated"
    assert zone["retest_count"] == 2


@pytest.mark.parametrize(
    "bad_candle",
    [
        candle(4, 10, 8, 9, 10),
        candle(4, 10, 11, 9, float("nan")),
    ],
)
def test_rejects_invalid_candle_data(bad_candle):
    candles = bullish_candles()
    candles.append(bad_candle)

    with pytest.raises(ValueError):
        analyze_supply_demand(candles, atr_period=2)


def test_rejects_candles_out_of_order():
    candles = bullish_candles()
    candles[1], candles[2] = candles[2], candles[1]

    with pytest.raises(ValueError):
        analyze_supply_demand(candles, atr_period=2)


def test_returns_empty_result_for_insufficient_atr_history():
    result = analyze_supply_demand(
        bullish_candles()[:2],
        atr_period=14,
    )

    assert result["total_zones"] == 0
    assert result["demand_zones"] == []
    assert result["supply_zones"] == []


def test_returns_candle_count():
    candles = bullish_candles()

    result = analyze_supply_demand(
        candles,
        atr_period=2,
    )

    assert result["candles_analyzed"] == len(candles)
