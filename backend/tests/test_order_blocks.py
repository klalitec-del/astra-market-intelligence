import pytest

from app.analysis.order_blocks import detect_order_blocks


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


def test_detects_bullish_order_block():
    candles = make_candles()

    # Bearish origin candle.
    candles[15] = {
        "timestamp": 15,
        "open": 102,
        "high": 103,
        "low": 99,
        "close": 100,
    }

    # Strong bullish displacement.
    candles[16] = {
        "timestamp": 16,
        "open": 100,
        "high": 110,
        "low": 100,
        "close": 109,
    }

    for index in range(17, len(candles)):
        candles[index] = {
            "timestamp": index,
            "open": 105,
            "high": 107,
            "low": 104,
            "close": 106,
        }

    result = detect_order_blocks(candles, atr_period=3)

    assert len(result) == 1

    block = result[0]

    assert block["direction"] == "bullish"
    assert block["type"] == "bullish_order_block"
    assert block["origin_index"] == 15
    assert block["zone_low"] == 99
    assert block["zone_high"] == 103
    assert block["confirmation_index"] == 16
    assert block["status"] == "fresh"


def test_detects_bearish_order_block():
    candles = make_candles()

    # Bullish origin candle.
    candles[15] = {
        "timestamp": 15,
        "open": 100,
        "high": 103,
        "low": 99,
        "close": 102,
    }

    # Strong bearish displacement.
    candles[16] = {
        "timestamp": 16,
        "open": 102,
        "high": 102,
        "low": 92,
        "close": 93,
    }

    for index in range(17, len(candles)):
        candles[index] = {
            "timestamp": index,
            "open": 96,
            "high": 98,
            "low": 94,
            "close": 95,
        }

    result = detect_order_blocks(candles, atr_period=3)

    assert len(result) == 1

    block = result[0]

    assert block["direction"] == "bearish"
    assert block["type"] == "bearish_order_block"
    assert block["origin_index"] == 15
    assert block["zone_low"] == 99
    assert block["zone_high"] == 103
    assert block["confirmation_index"] == 16
    assert block["status"] == "fresh"


def test_rejects_weak_displacement():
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
        "high": 102,
        "low": 99,
        "close": 101,
    }

    result = detect_order_blocks(candles, atr_period=3)

    assert result == []


def test_rejects_displacement_without_close_beyond_origin():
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
        "high": 105,
        "low": 99,
        "close": 102,
    }

    result = detect_order_blocks(candles, atr_period=3)

    assert result == []

def make_bullish_order_block_candles():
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
        "low": 100,
        "close": 109,
    }

    # Keep later candles outside the order-block zone.
    for index in range(17, len(candles)):
        candles[index] = {
            "timestamp": index,
            "open": 105,
            "high": 108,
            "low": 104,
            "close": 107,
        }

    return candles


def test_order_block_becomes_mitigated_on_first_revisit():
    candles = make_bullish_order_block_candles()

    candles[17] = {
        "timestamp": 17,
        "open": 100,
        "high": 102,
        "low": 98,
        "close": 101,
    }

    result = detect_order_blocks(candles, atr_period=3)

    assert len(result) == 1

    block = result[0]

    assert block["status"] == "mitigated"
    assert block["mitigated_index"] == 17
    assert block["retest_count"] == 1


def test_order_block_counts_separate_retests():
    candles = make_bullish_order_block_candles()

    # First revisit.
    candles[17] = {
        "timestamp": 17,
        "open": 100,
        "high": 102,
        "low": 98,
        "close": 101,
    }

    # Price leaves the zone.
    candles[18] = {
        "timestamp": 18,
        "open": 105,
        "high": 108,
        "low": 104,
        "close": 107,
    }

    # Second revisit.
    candles[19] = {
        "timestamp": 19,
        "open": 100,
        "high": 102,
        "low": 98,
        "close": 101,
    }

    result = detect_order_blocks(candles, atr_period=3)

    assert len(result) == 1

    block = result[0]

    assert block["status"] == "mitigated"
    assert block["retest_count"] == 2
    assert block["mitigated_index"] == 17
    assert block["last_interaction_index"] == 19


def test_bullish_order_block_becomes_invalidated():
    candles = make_bullish_order_block_candles()

    candles[17] = {
        "timestamp": 17,
        "open": 100,
        "high": 101,
        "low": 97,
        "close": 98,
    }

    result = detect_order_blocks(candles, atr_period=3)

    assert len(result) == 1

    block = result[0]

    assert block["status"] == "invalidated"
    assert block["invalidation_index"] == 17
    assert block["retest_count"] == 0
