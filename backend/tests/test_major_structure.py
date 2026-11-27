import pytest

from app.analysis.major_structure import detect_major_swings


def make_candles(count=30):
    candles = []

    for i in range(count):
        candles.append({
            "timestamp": i,
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.0,
        })

    return candles


def test_detects_confirmed_major_swing_high():
    candles = make_candles()

    candles[15]["high"] = 110.0
    candles[15]["low"] = 100.0

    swings = detect_major_swings(candles)

    swing = next(
        (
            item for item in swings
            if item["type"] == "swing_high"
            and item["index"] == 15
        ),
        None,
    )

    assert swing is not None
    assert swing["price"] == 110.0
    assert swing["confirmed_at_index"] == 20
    assert swing["prominence_atr"] >= 1.5


def test_detects_confirmed_major_swing_low():
    candles = make_candles()

    candles[15]["high"] = 100.0
    candles[15]["low"] = 90.0

    swings = detect_major_swings(candles)

    swing = next(
        (
            item for item in swings
            if item["type"] == "swing_low"
            and item["index"] == 15
        ),
        None,
    )

    assert swing is not None
    assert swing["price"] == 90.0
    assert swing["confirmed_at_index"] == 20
    assert swing["prominence_atr"] >= 1.5


def test_filters_swings_without_enough_atr_prominence():
    candles = make_candles()

    candles[15]["high"] = 101.5
    candles[15]["low"] = 99.5

    swings = detect_major_swings(candles)

    assert not any(
        item["type"] == "swing_high"
        and item["index"] == 15
        for item in swings
    )


def test_major_swing_uses_wider_confirmation_window():
    candles = make_candles()

    candles[15]["high"] = 110.0
    candles[15]["low"] = 100.0

    # A higher high inside the right-hand confirmation window
    # invalidates the candidate at index 15.
    candles[18]["high"] = 111.0

    swings = detect_major_swings(candles)

    assert not any(
        item["type"] == "swing_high"
        and item["index"] == 15
        for item in swings
    )


def test_major_swing_requires_right_hand_confirmation_candles():
    candles = make_candles()

    candles[15]["high"] = 110.0
    candles[15]["low"] = 100.0

    swings = detect_major_swings(candles[:20])

    assert not any(
        item["type"] == "swing_high"
        and item["index"] == 15
        for item in swings
    )


def test_major_swing_can_detect_high_and_low_independently():
    candles = make_candles()

    candles[15]["high"] = 110.0
    candles[15]["low"] = 90.0

    swings = detect_major_swings(candles)

    detected_types = {
        item["type"]
        for item in swings
        if item["index"] == 15
    }

    assert detected_types == {"swing_high", "swing_low"}


def test_major_swing_parameters_are_configurable():
    candles = make_candles()

    candles[15]["high"] = 110.0
    candles[15]["low"] = 100.0

    swings = detect_major_swings(
        candles,
        left_bars=3,
        right_bars=3,
        atr_period=10,
        prominence_atr=1.0,
    )

    swing = next(
        item for item in swings
        if item["type"] == "swing_high"
        and item["index"] == 15
    )

    assert swing["confirmed_at_index"] == 18


def test_rejects_invalid_candle_data():
    candles = make_candles()
    candles[15]["high"] = 90.0

    with pytest.raises(ValueError):
        detect_major_swings(candles)


def test_rejects_invalid_parameters():
    candles = make_candles()

    with pytest.raises(ValueError):
        detect_major_swings(candles, left_bars=0)

    with pytest.raises(ValueError):
        detect_major_swings(candles, prominence_atr=0)


def make_event_candles(count=25):
    return [
        {
            "timestamp": i,
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.0,
        }
        for i in range(count)
    ]


def controlled_major_swings():
    return [
        {
            "type": "swing_high",
            "index": 5,
            "confirmed_at_index": 10,
            "timestamp": 5,
            "price": 110.0,
            "atr": 2.0,
            "prominence": 11.0,
            "prominence_atr": 5.5,
        },
        {
            "type": "swing_low",
            "index": 7,
            "confirmed_at_index": 12,
            "timestamp": 7,
            "price": 90.0,
            "atr": 2.0,
            "prominence": 11.0,
            "prominence_atr": 5.5,
        },
    ]


def test_major_bullish_bos_requires_close_above_confirmed_swing(
    monkeypatch,
):
    import app.analysis.major_structure as major_module

    candles = make_event_candles()
    candles[11].update(open=100.0, high=112.0, close=111.0)

    monkeypatch.setattr(
        major_module,
        "detect_major_swings",
        lambda *args, **kwargs: controlled_major_swings(),
    )

    result = major_module.analyze_major_structure(candles)

    structural_events = [
        event for event in result["major_events"]
        if event["type"] in ("BOS", "CHOCH")
    ]

    assert len(structural_events) == 1
    assert structural_events[0]["type"] == "BOS"
    assert structural_events[0]["direction"] == "bullish"
    assert structural_events[0]["level"] == 110.0
    assert result["current_major_structural_direction"] == "bullish"


def test_major_bearish_choch_reverses_bullish_major_structure(
    monkeypatch,
):
    import app.analysis.major_structure as major_module

    candles = make_event_candles()

    # First, close above the confirmed major swing high.
    candles[11].update(open=100.0, high=112.0, close=111.0)

    # Then, close below the confirmed major swing low.
    candles[13].update(open=100.0, low=88.0, close=89.0)

    monkeypatch.setattr(
        major_module,
        "detect_major_swings",
        lambda *args, **kwargs: controlled_major_swings(),
    )

    result = major_module.analyze_major_structure(candles)

    structural_events = [
        event for event in result["major_events"]
        if event["type"] in ("BOS", "CHOCH")
    ]

    assert [event["type"] for event in structural_events] == [
        "BOS",
        "CHOCH",
    ]
    assert structural_events[1]["direction"] == "bearish"
    assert result["current_major_structural_direction"] == "bearish"


def test_major_swing_cannot_be_used_before_confirmation(
    monkeypatch,
):
    import app.analysis.major_structure as major_module

    candles = make_event_candles()

    # Price crosses the level before its confirmation candle.
    candles[9].update(open=100.0, high=112.0, close=111.0)

    monkeypatch.setattr(
        major_module,
        "detect_major_swings",
        lambda *args, **kwargs: controlled_major_swings(),
    )

    result = major_module.analyze_major_structure(candles)

    assert not any(
        event["type"] in ("BOS", "CHOCH")
        for event in result["major_events"]
    )


def test_major_swing_becomes_usable_after_confirmation_candle(
    monkeypatch,
):
    import app.analysis.major_structure as major_module

    candles = make_event_candles()

    # The high is confirmed at index 10.
    # It is crossed on index 11, not on index 10.
    candles[11].update(open=100.0, high=112.0, close=111.0)

    monkeypatch.setattr(
        major_module,
        "detect_major_swings",
        lambda *args, **kwargs: controlled_major_swings(),
    )

    result = major_module.analyze_major_structure(candles)

    event = next(
        event for event in result["major_events"]
        if event["type"] == "BOS"
    )

    assert event["timestamp"] == 11


def test_major_liquidity_sweep_does_not_change_major_trend(
    monkeypatch,
):
    import app.analysis.major_structure as major_module

    candles = make_event_candles()

    # Wick crosses the high, but the candle closes below it.
    candles[11].update(
        open=100.0,
        high=112.0,
        close=109.0,
    )

    monkeypatch.setattr(
        major_module,
        "detect_major_swings",
        lambda *args, **kwargs: controlled_major_swings(),
    )

    result = major_module.analyze_major_structure(candles)

    sweeps = [
        event for event in result["major_events"]
        if event["type"] == "liquidity_sweep"
    ]

    assert len(sweeps) == 1
    assert sweeps[0]["direction"] == "above_high"
    assert result["current_major_structural_direction"] == "neutral"

    high_level = next(
        level for level in result["major_liquidity_levels"]
        if level["type"] == "swing_high"
    )

    assert high_level["status"] == "swept"


def test_major_protected_low_waits_for_confirmation_then_breaks(
    monkeypatch,
):
    import app.analysis.major_structure as major_module

    candles = make_event_candles()

    # Bullish BOS at candle 11.
    candles[11].update(open=100.0, high=112.0, close=111.0)

    # The candidate protected low is confirmed at candle 12.
    # It becomes available from candle 13.
    candles[13].update(open=100.0, low=88.0, close=89.0)

    monkeypatch.setattr(
        major_module,
        "detect_major_swings",
        lambda *args, **kwargs: controlled_major_swings(),
    )

    result = major_module.analyze_major_structure(candles)

    protected_low = result["protected_levels"]["protected_low"]

    assert protected_low is not None
    assert protected_low["index"] == 7
    assert protected_low["price"] == 90.0
    assert protected_low["confirmed_at_index"] == 12
    assert protected_low["status"] == "broken"
