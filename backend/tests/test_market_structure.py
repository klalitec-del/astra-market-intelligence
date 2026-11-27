import pytest

from app.analysis.market_structure import (
    analyze_structure,
    classify_market_structure,
    detect_swings,
    get_structure_details,
)

def make_candles():
    """Create predictable fictional candles for testing."""

    highs = [8, 9, 12, 9, 8, 7, 8, 9, 8, 7]
    lows = [5, 6, 7, 6, 5, 2, 5, 6, 5, 4]

    candles = []

    for i, (high, low) in enumerate(zip(highs, lows)):
        price = (high + low) / 2

        candles.append({
            "timestamp": f"2026-01-01T00:{i:02d}:00+00:00",
            "open": price,
            "high": high,
            "low": low,
            "close": price,
        })

    return candles


def test_detects_confirmed_swing_high():
    candles = make_candles()

    swings = detect_swings(candles)

    swing_highs = [
        swing for swing in swings
        if swing["type"] == "swing_high"
    ]

    assert any(
        swing["index"] == 2
        and swing["price"] == 12
        and swing["confirmed_at_index"] == 4
        for swing in swing_highs
    )


def test_detects_confirmed_swing_low():
    candles = make_candles()

    swings = detect_swings(candles)

    swing_lows = [
        swing for swing in swings
        if swing["type"] == "swing_low"
    ]

    assert any(
        swing["index"] == 5
        and swing["price"] == 2
        and swing["confirmed_at_index"] == 7
        for swing in swing_lows
    )


def test_swing_confirmation_waits_for_right_hand_candles():
    candles = make_candles()

    swings = detect_swings(candles)

    swing_high = next(
        swing for swing in swings
        if swing["type"] == "swing_high"
        and swing["index"] == 2
    )

    # The swing occurs at candle 2, but cannot be confirmed
    # until candle 4 has completed.
    assert swing_high["index"] == 2
    assert swing_high["confirmed_at_index"] == 4


def test_analysis_returns_expected_fields():
    result = analyze_structure(make_candles())

    assert result["candles_analyzed"] == 10
    assert result["current_structural_direction"] in {
        "bullish",
        "bearish",
        "neutral",
    }

    assert isinstance(result["swings"], list)
    assert isinstance(result["events"], list)
    assert isinstance(result["liquidity_levels"], list)


def test_analysis_rejects_fewer_than_ten_candles():
    candles = make_candles()[:9]

    with pytest.raises(ValueError, match="At least 10 candles"):
        analyze_structure(candles)


def make_structure_test_candles():
    """Create candles with a known bullish break followed by a bearish break."""

    values = [
        (7, 9, 6, 8),
        (8, 10, 5, 7),
        (7, 12, 6, 9),
        (9, 9, 5, 6),
        (6, 8, 4, 5),
        (5, 9, 5, 8),
        (8, 14, 7, 13),
        (13, 14, 6, 10),
        (10, 11, 3, 3.5),
        (3.5, 5, 2, 3),
    ]

    candles = []

    for i, (open_price, high, low, close) in enumerate(values):
        candles.append({
            "timestamp": f"2026-01-01T00:{i:02d}:00+00:00",
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
        })

    return candles


def test_detects_bullish_bos():
    result = analyze_structure(make_structure_test_candles())

    bullish_bos = [
        event for event in result["events"]
        if event["type"] == "BOS"
        and event["direction"] == "bullish"
    ]

    assert len(bullish_bos) >= 1
    assert bullish_bos[0]["level"] == 12


def test_detects_bearish_choch_after_bullish_structure():
    result = analyze_structure(make_structure_test_candles())

    bearish_choch = [
        event for event in result["events"]
        if event["type"] == "CHOCH"
        and event["direction"] == "bearish"
    ]

    assert len(bearish_choch) >= 1
    assert bearish_choch[0]["level"] == 4


def test_detects_potential_liquidity_sweep():
    candles = make_structure_test_candles()

    # Candle 6 trades above the swing high at 12,
    # but closes back below it.
    candles[6]["high"] = 13
    candles[6]["open"] = 10
    candles[6]["low"] = 9
    candles[6]["close"] = 11

    result = analyze_structure(candles)

    sweeps = [
        event for event in result["events"]
        if event["type"] == "liquidity_sweep"
        and event["direction"] == "above_high"
        and event["level"] == 12
    ]

    assert len(sweeps) >= 1

def test_equal_highs_do_not_create_a_confirmed_swing_high():
    candles = [
        {
            "timestamp": f"2026-01-01T00:{i:02d}:00+00:00",
            "open": 9,
            "high": high,
            "low": 5,
            "close": 8,
        }
        for i, high in enumerate([10, 11, 12, 12, 11, 10, 9])
    ]

    swings = detect_swings(candles)

    # The two equal highs mean neither candle is a
    # unique swing high under our strict swing definition.
    swing_highs_at_12 = [
        swing for swing in swings
        if swing["type"] == "swing_high"
        and swing["price"] == 12
    ]

    assert swing_highs_at_12 == []


def test_api_rejects_invalid_candle_prices():
    from pydantic import ValidationError
    from app.main import Candle

    with pytest.raises(ValidationError):
        Candle(
            timestamp="2026-01-01T00:00:00+00:00",
            open=10,
            high=8,
            low=5,
            close=9,
        )


def test_swing_high_and_low_are_tracked_independently():
    from app.analysis.market_structure import analyze_structure

    candles = []

    for i in range(12):
        candles.append({
            "timestamp": i,
            "open": 10.0,
            "high": 12.0,
            "low": 8.0,
            "close": 10.0,
            "volume": 100.0,
        })

    candles[5]["high"] = 15.0
    candles[5]["low"] = 5.0

    result = analyze_structure(candles)

    swing_types_at_index_5 = {
        swing["type"]
        for swing in result["swings"]
        if swing["index"] == 5
    }

    assert swing_types_at_index_5 == {"swing_high", "swing_low"}

def test_same_candle_breaking_both_levels_is_not_assumed_to_break_both():
    from app.analysis.market_structure import analyze_structure

    candles = []

    for i in range(12):
        candles.append({
            "timestamp": i,
            "open": 100.0,
            "high": 104.0,
            "low": 96.0,
            "close": 100.0,
            "volume": 100.0,
        })

    # Create a confirmed swing high and swing low.
    candles[5]["high"] = 108.0
    candles[5]["low"] = 92.0

    # Price closes above the high, but its wick also
    # extends below the low during the same candle.
    candles[9] = {
        "timestamp": 9,
        "open": 100.0,
        "high": 110.0,
        "low": 90.0,
        "close": 105.0,
        "volume": 100.0,
    }

    result = analyze_structure(candles)

    structural_events = [
        event for event in result["events"]
        if event["type"] in {"BOS", "CHOCH"}
        and event["timestamp"] == 9
    ]

    assert len(structural_events) <= 1

def test_broken_swing_is_not_also_marked_as_swept_on_same_candle():
    candles = make_structure_test_candles()

    # Candle 6 closes above the confirmed swing high at 12,
    # so it breaks that level rather than sweeping it.
    candles[6]["open"] = 11
    candles[6]["high"] = 14
    candles[6]["low"] = 10
    candles[6]["close"] = 13

    result = analyze_structure(candles)

    high_level = next(
        level for level in result["liquidity_levels"]
        if level["type"] == "swing_high"
        and level["price"] == 12
    )

    assert high_level["status"] == "broken"

    sweeps_of_same_level = [
        event for event in result["events"]
        if event["type"] == "liquidity_sweep"
        and event["direction"] == "above_high"
        and event["level"] == 12
        and event["timestamp"] == candles[6]["timestamp"]
    ]

    assert sweeps_of_same_level == []

def test_all_crossed_swing_highs_are_marked_broken():
    candles = []

    # Create 12 valid candles with stable prices.
    for i in range(12):
        candles.append({
            "timestamp": i,
            "open": 100.0,
            "high": 104.0,
            "low": 96.0,
            "close": 100.0,
            "volume": 100.0,
        })

    # Create two swing highs at different prices.
    candles[2]["high"] = 110.0
    candles[5]["high"] = 108.0

    # Close above both highs after they have been confirmed.
    candles[9] = {
        "timestamp": 9,
        "open": 105.0,
        "high": 112.0,
        "low": 103.0,
        "close": 111.0,
        "volume": 100.0,
    }

    result = analyze_structure(candles)

    high_levels = [
        level for level in result["liquidity_levels"]
        if level["type"] == "swing_high"
        and level["price"] in {108.0, 110.0}
    ]

    assert len(high_levels) == 2
    assert all(level["status"] == "broken" for level in high_levels)

def test_newly_confirmed_swing_is_not_used_on_confirmation_candle():
    candles = []

    highs = [9, 10, 12, 9, 8, 11, 9, 8, 7, 6]
    lows = [6, 7, 8, 5, 4, 6, 5, 4, 3, 2]

    for i, (high, low) in enumerate(zip(highs, lows)):
        close = (high + low) / 2

        candles.append({
            "timestamp": i,
            "open": close,
            "high": high,
            "low": low,
            "close": close,
        })

    # Candle 2 has a high of 12.
    # Candle 4 confirms it as a swing high.
    # Candle 4 also closes above 12.
    candles[4]["open"] = 11
    candles[4]["high"] = 14
    candles[4]["low"] = 10
    candles[4]["close"] = 13

    result = analyze_structure(candles)

    breaks_on_confirmation = [
        event for event in result["events"]
        if event["timestamp"] == 4
        and event["type"] in {"BOS", "CHOCH"}
        and event["level"] == 12
    ]

    assert breaks_on_confirmation == []

def test_classify_bullish_market_structure():
    from app.analysis.market_structure import classify_market_structure

    swings = [
        {"type": "swing_high", "price": 1.1050},
        {"type": "swing_low", "price": 1.1000},
        {"type": "swing_high", "price": 1.1100},
        {"type": "swing_low", "price": 1.1030},
    ]

    assert classify_market_structure(swings) == "bullish"


def test_classify_bearish_market_structure():
    from app.analysis.market_structure import classify_market_structure

    swings = [
        {"type": "swing_high", "price": 1.1100},
        {"type": "swing_low", "price": 1.1050},
        {"type": "swing_high", "price": 1.1070},
        {"type": "swing_low", "price": 1.1000},
    ]

    assert classify_market_structure(swings) == "bearish"


def test_classify_mixed_market_structure():
    from app.analysis.market_structure import classify_market_structure

    swings = [
        {"type": "swing_high", "price": 1.1050},
        {"type": "swing_low", "price": 1.1000},
        {"type": "swing_high", "price": 1.1100},
        {"type": "swing_low", "price": 1.0980},
    ]

    assert classify_market_structure(swings) == "mixed"


def test_classify_insufficient_market_structure():
    from app.analysis.market_structure import classify_market_structure

    swings = [
        {"type": "swing_high", "price": 1.1050},
        {"type": "swing_low", "price": 1.1000},
    ]

    assert classify_market_structure(swings) == "insufficient"


def test_equal_swing_highs_produce_mixed_structure():
    swings = [
        {"type": "swing_high", "price": 1.1050},
        {"type": "swing_high", "price": 1.1050},
        {"type": "swing_low", "price": 1.1000},
        {"type": "swing_low", "price": 1.1030},
    ]

    assert classify_market_structure(swings) == "mixed"


def test_equal_swing_lows_produce_mixed_structure():
    swings = [
        {"type": "swing_high", "price": 1.1050},
        {"type": "swing_high", "price": 1.1100},
        {"type": "swing_low", "price": 1.1000},
        {"type": "swing_low", "price": 1.1000},
    ]

    assert classify_market_structure(swings) == "mixed"


def test_conflicting_swing_patterns_produce_mixed_structure():
    swings = [
        {"type": "swing_high", "price": 1.1050},
        {"type": "swing_high", "price": 1.1100},
        {"type": "swing_low", "price": 1.1030},
        {"type": "swing_low", "price": 1.1000},
    ]

    assert classify_market_structure(swings) == "mixed"


def test_missing_swing_type_produces_insufficient_structure():
    swings = [
        {"type": "swing_high", "price": 1.1050},
        {"type": "swing_high", "price": 1.1100},
        {"type": "swing_low", "price": 1.1000},
    ]

    assert classify_market_structure(swings) == "insufficient"


def test_structure_details_explains_rising_highs_and_lows():
    swings = [
        {"type": "swing_high", "price": 1.10},
        {"type": "swing_high", "price": 1.15},
        {"type": "swing_low", "price": 1.05},
        {"type": "swing_low", "price": 1.08},
    ]

    details = get_structure_details(swings)

    assert details["highs_direction"] == "rising"
    assert details["lows_direction"] == "rising"
    assert details["previous_swing_high"] == 1.10
    assert details["latest_swing_high"] == 1.15
    assert details["previous_swing_low"] == 1.05
    assert details["latest_swing_low"] == 1.08
    assert "rising" in details["explanation"]


def test_structure_details_explains_falling_highs_and_lows():
    swings = [
        {"type": "swing_high", "price": 1.15},
        {"type": "swing_high", "price": 1.10},
        {"type": "swing_low", "price": 1.08},
        {"type": "swing_low", "price": 1.05},
    ]

    details = get_structure_details(swings)

    assert details["highs_direction"] == "falling"
    assert details["lows_direction"] == "falling"
    assert "falling" in details["explanation"]


def test_structure_details_handles_insufficient_swings():
    swings = [
        {"type": "swing_high", "price": 1.10},
        {"type": "swing_low", "price": 1.05},
    ]

    details = get_structure_details(swings)

    assert details["highs_direction"] == "insufficient"
    assert details["lows_direction"] == "insufficient"
    assert details["previous_swing_high"] is None
    assert details["latest_swing_low"] is None
    assert "Not enough" in details["explanation"]



def test_swing_is_not_available_before_confirmation():
    candles = make_structure_test_candles()

    result = analyze_structure(candles)

    swing = next(
        swing for swing in result["swings"]
        if swing["type"] == "swing_high"
        and swing["index"] == 2
    )

    assert swing["confirmed_at_index"] == 4


def test_analysis_rejects_unordered_candles():
    candles = make_candles()
    candles[0], candles[1] = candles[1], candles[0]

    # This test will pass only after chronological input
    # validation is implemented in analyze_structure().
    with pytest.raises(ValueError, match="chronological"):
        analyze_structure(candles)


def test_analysis_rejects_invalid_high_price():
    candles = make_candles()
    candles[5]["high"] = 1

    with pytest.raises(ValueError, match="invalid high"):
        analyze_structure(candles)


def test_analysis_rejects_non_finite_prices():
    candles = make_candles()
    candles[5]["close"] = float("nan")

    with pytest.raises(ValueError, match="invalid close"):
        analyze_structure(candles)



def test_initial_bullish_break_classification():
    result = analyze_structure(make_structure_test_candles())

    bullish_break = next(
        event for event in result["events"]
        if event["type"] == "BOS"
        and event["direction"] == "bullish"
    )

    assert bullish_break["classification"] == "initial_break"


def test_initial_bearish_break_classification():
    candles = make_structure_test_candles()

    # Reflect prices to create the bearish equivalent.
    for candle in candles:
        original_high = candle["high"]
        original_low = candle["low"]

        candle["high"] = 20 - original_low
        candle["low"] = 20 - original_high
        candle["open"] = 20 - candle["open"]
        candle["close"] = 20 - candle["close"]

    result = analyze_structure(candles)

    bearish_break = next(
        event for event in result["events"]
        if event["type"] == "BOS"
        and event["direction"] == "bearish"
    )

    assert bearish_break["classification"] == "initial_break"


def test_bearish_continuation_bos_classification():
    candles = make_structure_test_candles()

    # Create a new confirmed swing low after the bearish CHOCH.
    extra_candles = [
        (3, 5, 3, 4),
        (4, 6, 3, 5),
        (5, 6, 4, 5),
        (5, 5, 1, 1.5),
    ]

    for i, (open_price, high, low, close) in enumerate(
        extra_candles, start=len(candles)
    ):
        candles.append({
            "timestamp": f"2026-01-01T00:{i:02d}:00+00:00",
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
        })

    result = analyze_structure(candles)

    bearish_continuation = [
        event for event in result["events"]
        if event["type"] == "BOS"
        and event["direction"] == "bearish"
        and event["classification"] == "continuation"
    ]

    assert len(bearish_continuation) >= 1


def test_bearish_choch_is_classified_as_reversal():
    result = analyze_structure(make_structure_test_candles())

    bearish_choch = next(
        event for event in result["events"]
        if event["type"] == "CHOCH"
        and event["direction"] == "bearish"
    )

    assert bearish_choch["classification"] == "reversal"

def test_classification_uses_chronological_swing_indices():
    swings = [
        {"type": "swing_high", "price": 1.1100, "index": 5},
        {"type": "swing_low", "price": 1.1030, "index": 6},
        {"type": "swing_high", "price": 1.1050, "index": 1},
        {"type": "swing_low", "price": 1.1000, "index": 2},
    ]

    assert classify_market_structure(swings) == "bullish"


def test_structure_details_uses_chronological_swing_indices():
    swings = [
        {"type": "swing_high", "price": 1.1100, "index": 5},
        {"type": "swing_low", "price": 1.1030, "index": 6},
        {"type": "swing_high", "price": 1.1050, "index": 1},
        {"type": "swing_low", "price": 1.1000, "index": 2},
    ]

    details = get_structure_details(swings)

    assert details["highs_direction"] == "rising"
    assert details["lows_direction"] == "rising"
    assert details["previous_swing_high"] == 1.1050
    assert details["latest_swing_high"] == 1.1100
    assert details["previous_swing_low"] == 1.1000
    assert details["latest_swing_low"] == 1.1030


def test_classification_rejects_mixed_indexed_and_unindexed_swings():
    swings = [
        {"type": "swing_high", "price": 1.1050, "index": 1},
        {"type": "swing_high", "price": 1.1100, "index": 5},
        {"type": "swing_low", "price": 1.1000},
        {"type": "swing_low", "price": 1.1030, "index": 6},
    ]

    with pytest.raises(
        ValueError,
        match="All swing records must contain an index",
    ):
        classify_market_structure(swings)


@pytest.mark.parametrize("invalid_index", [-1, True, 1.5, "2"])
def test_classification_rejects_invalid_swing_indices(invalid_index):
    swings = [
        {"type": "swing_high", "price": 1.1050, "index": 1},
        {"type": "swing_high", "price": 1.1100, "index": 5},
        {"type": "swing_low", "price": 1.1000, "index": 2},
        {"type": "swing_low", "price": 1.1030, "index": invalid_index},
    ]

    with pytest.raises(
        ValueError,
        match="Swing indices must be non-negative integers",
    ):
        classify_market_structure(swings)


def test_same_candle_breaking_both_levels_records_bearish_break_and_high_sweep():
    candles = []

    for i in range(12):
        candles.append({
            "timestamp": i,
            "open": 100.0,
            "high": 104.0,
            "low": 96.0,
            "close": 100.0,
            "volume": 100.0,
        })

    # Create a confirmed swing high and swing low.
    candles[5]["high"] = 108.0
    candles[5]["low"] = 92.0

    # Price crosses both levels intrabar but closes below
    # the swing low.
    candles[9] = {
        "timestamp": 9,
        "open": 100.0,
        "high": 110.0,
        "low": 88.0,
        "close": 89.0,
        "volume": 100.0,
    }

    result = analyze_structure(candles)

    events = [
        event for event in result["events"]
        if event["timestamp"] == 9
    ]

    structural_events = [
        event for event in events
        if event["type"] in {"BOS", "CHOCH"}
    ]

    assert len(structural_events) == 1
    assert structural_events[0]["type"] == "BOS"
    assert structural_events[0]["direction"] == "bearish"

    assert any(
        event["type"] == "liquidity_sweep"
        and event["direction"] == "above_high"
        for event in events
    )

    assert not any(
        event["type"] == "ambiguous_break"
        for event in events
    )

def test_internal_protected_low_is_assigned_after_bos_confirmation_delay():
    result = analyze_structure(make_structure_test_candles())

    protected_levels = result["protected_levels"]
    protected_low = protected_levels["protected_low"]

    # The swing low at index 4 is confirmed on the BOS candle
    # at index 6, so it becomes available from index 7.
    assert protected_low is not None
    assert protected_low["index"] == 4
    assert protected_low["price"] == 4
    assert protected_low["confirmed_at_index"] == 6

    # The later bearish close below 4 breaks the protected low.
    assert protected_low["status"] == "broken"
