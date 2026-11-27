import pytest

from app.analysis.points_of_interest import detect_points_of_interest


def make_candles(count=20, open_price=100, high=102, low=98, close=100):
    return [
        {
            "timestamp": index,
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
        }
        for index in range(count)
    ]


def test_detects_bullish_poi():
    candles = make_candles()

    # Bearish origin candle.
    candles[15] = {
        "timestamp": 15,
        "open": 102,
        "high": 103,
        "low": 99,
        "close": 100,
    }

    # Bullish displacement candle.
    candles[16] = {
        "timestamp": 16,
        "open": 100,
        "high": 110,
        "low": 99,
        "close": 109,
    }

    # Keep subsequent candles above the POI zone.
    for index in range(17, len(candles)):
        candles[index] = {
            "timestamp": index,
            "open": 105,
            "high": 107,
            "low": 104,
            "close": 106,
        }

    events = [
        {
            "type": "BOS",
            "direction": "bullish",
            "index": 16,
            "level": 105,
            "classification": "continuation",
        }
    ]

    result = detect_points_of_interest(
        candles,
        events,
        atr_period=3,
    )

    assert len(result) == 1

    poi = result[0]

    assert poi["direction"] == "bullish"
    assert poi["type"] == "bullish_poi"
    assert poi["origin_index"] == 15
    assert poi["zone_low"] == 99
    assert poi["zone_high"] == 103
    assert poi["confirmed_at_index"] == 16
    assert poi["confirmation_event"] == "BOS"
    assert poi["status"] == "fresh"


def test_detects_bearish_poi():
    candles = make_candles()

    # Bullish origin candle.
    candles[15] = {
        "timestamp": 15,
        "open": 100,
        "high": 103,
        "low": 99,
        "close": 102,
    }

    # Bearish displacement candle.
    candles[16] = {
        "timestamp": 16,
        "open": 102,
        "high": 103,
        "low": 92,
        "close": 93,
    }

    # Keep subsequent candles below the POI zone.
    for index in range(17, len(candles)):
        candles[index] = {
            "timestamp": index,
            "open": 96,
            "high": 98,
            "low": 94,
            "close": 95,
        }

    events = [
        {
            "type": "CHOCH",
            "direction": "bearish",
            "index": 16,
            "level": 97,
            "classification": "reversal",
        }
    ]

    result = detect_points_of_interest(
        candles,
        events,
        atr_period=3,
    )

    assert len(result) == 1

    poi = result[0]

    assert poi["direction"] == "bearish"
    assert poi["type"] == "bearish_poi"
    assert poi["origin_index"] == 15
    assert poi["zone_low"] == 99
    assert poi["zone_high"] == 103
    assert poi["confirmed_at_index"] == 16
    assert poi["confirmation_event"] == "CHOCH"
    assert poi["status"] == "fresh"


def test_bullish_poi_becomes_mitigated_after_revisit():
    candles = make_candles()

    candles[15] = {
        "timestamp": 15,
        "open": 102,
        "high": 103,
        "low": 99,
        "close": 100,
    }

    candles[16] = {
        "timestamp": 16,
        "open": 100,
        "high": 110,
        "low": 99,
        "close": 109,
    }

    # First revisit of the bullish POI.
    candles[17] = {
        "timestamp": 17,
        "open": 101,
        "high": 102,
        "low": 100,
        "close": 101,
    }

    events = [
        {
            "type": "BOS",
            "direction": "bullish",
            "index": 16,
            "level": 105,
            "classification": "continuation",
        }
    ]

    result = detect_points_of_interest(
        candles,
        events,
        atr_period=3,
    )

    poi = result[0]

    assert poi["status"] == "mitigated"
    assert poi["mitigated_at_index"] == 17
    assert poi["invalidated_at_index"] is None


def test_bearish_poi_becomes_invalidated_after_close_above_zone():
    candles = make_candles()

    candles[15] = {
        "timestamp": 15,
        "open": 100,
        "high": 103,
        "low": 99,
        "close": 102,
    }

    candles[16] = {
        "timestamp": 16,
        "open": 102,
        "high": 103,
        "low": 92,
        "close": 93,
    }

    # This candle overlaps the zone but closes above it.
    candles[17] = {
        "timestamp": 17,
        "open": 102,
        "high": 105,
        "low": 100,
        "close": 104,
    }

    events = [
        {
            "type": "CHOCH",
            "direction": "bearish",
            "index": 16,
            "level": 97,
            "classification": "reversal",
        }
    ]

    result = detect_points_of_interest(
        candles,
        events,
        atr_period=3,
    )

    poi = result[0]

    assert poi["status"] == "invalidated"
    assert poi["invalidated_at_index"] == 17
    assert poi["mitigated_at_index"] is None


def test_poi_lifecycle_does_not_start_before_confirmation():
    candles = make_candles()

    # Bullish origin candle.
    candles[15] = {
        "timestamp": 15,
        "open": 102,
        "high": 103,
        "low": 99,
        "close": 100,
    }

    # Displacement candle touches the origin zone.
    candles[16] = {
        "timestamp": 16,
        "open": 100,
        "high": 110,
        "low": 99,
        "close": 109,
    }

    # Subsequent candles stay outside the zone.
    for index in range(17, len(candles)):
        candles[index] = {
            "timestamp": index,
            "open": 105,
            "high": 107,
            "low": 104,
            "close": 106,
        }

    events = [
        {
            "type": "BOS",
            "direction": "bullish",
            "index": 16,
            "level": 105,
            "classification": "continuation",
        }
    ]

    result = detect_points_of_interest(
        candles,
        events,
        atr_period=3,
    )

    poi = result[0]

    assert poi["status"] == "fresh"
    assert poi["mitigated_at_index"] is None
    assert poi["invalidated_at_index"] is None


def test_rejects_weak_displacement():
    candles = make_candles()

    candles[15] = {
        "timestamp": 15,
        "open": 102,
        "high": 103,
        "low": 99,
        "close": 100,
    }

    # Small bullish body: insufficient displacement.
    candles[16] = {
        "timestamp": 16,
        "open": 100,
        "high": 102,
        "low": 99,
        "close": 101,
    }

    events = [
        {
            "type": "BOS",
            "direction": "bullish",
            "index": 16,
            "level": 100.5,
        }
    ]

    result = detect_points_of_interest(
        candles,
        events,
        atr_period=3,
    )

    assert result == []


def test_rejects_bullish_displacement_with_poor_close():
    candles = make_candles()

    candles[15] = {
        "timestamp": 15,
        "open": 102,
        "high": 103,
        "low": 99,
        "close": 100,
    }

    # Large bullish body, but close is too far from the high.
    candles[16] = {
        "timestamp": 16,
        "open": 100,
        "high": 110,
        "low": 99,
        "close": 104,
    }

    events = [
        {
            "type": "BOS",
            "direction": "bullish",
            "index": 16,
            "level": 103,
        }
    ]

    result = detect_points_of_interest(
        candles,
        events,
        atr_period=3,
    )

    assert result == []


@pytest.mark.parametrize("bad_index", [-1, 20, True, 1.5])
def test_rejects_invalid_event_indices(bad_index):
    candles = make_candles()

    events = [
        {
            "type": "BOS",
            "direction": "bullish",
            "index": bad_index,
        }
    ]

    with pytest.raises(ValueError):
        detect_points_of_interest(
            candles,
            events,
            atr_period=3,
        )


def test_rejects_structural_event_without_index():
    candles = make_candles()

    events = [
        {
            "type": "BOS",
            "direction": "bullish",
        }
    ]

    with pytest.raises(ValueError, match="must contain a candle index"):
        detect_points_of_interest(
            candles,
            events,
            atr_period=3,
        )


def test_rejects_invalid_structural_event_direction():
    candles = make_candles()

    events = [
        {
            "type": "BOS",
            "direction": "sideways",
            "index": 16,
        }
    ]

    with pytest.raises(ValueError, match="valid direction"):
        detect_points_of_interest(
            candles,
            events,
            atr_period=3,
        )


@pytest.mark.parametrize(
    "parameter,value",
    [
        ("atr_period", 0),
        ("displacement_atr", 0),
        ("origin_lookback", 0),
        ("close_position_threshold", 0.5),
    ],
)
def test_rejects_invalid_parameters(parameter, value):
    candles = make_candles()

    events = []

    with pytest.raises(ValueError):
        detect_points_of_interest(
            candles,
            events,
            **{parameter: value},
        )
