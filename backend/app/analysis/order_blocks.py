from typing import Any

from app.analysis.volatility import calculate_atr


MAX_CONFIRMATION_CANDLES = 3
MIN_DISPLACEMENT_ATR = 1.0


def _validate_candles(candles: list[dict[str, Any]]) -> None:
    """Validate candle data."""

    if not isinstance(candles, list):
        raise ValueError("Candles must be provided as a list.")

    required_keys = {
        "timestamp",
        "open",
        "high",
        "low",
        "close",
    }

    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError(f"Candle {index} must be a dictionary.")

        if not required_keys.issubset(candle):
            raise ValueError(f"Candle {index} is missing required fields.")

        try:
            open_price = float(candle["open"])
            high = float(candle["high"])
            low = float(candle["low"])
            close = float(candle["close"])
        except (TypeError, ValueError):
            raise ValueError(f"Candle {index} contains invalid prices.")

        if not all(
            value == value and abs(value) != float("inf")
            for value in (open_price, high, low, close)
        ):
            raise ValueError(f"Candle {index} contains non-finite prices.")

        if (
            low > high
            or low > min(open_price, close)
            or high < max(open_price, close)
        ):
            raise ValueError(f"Candle {index} has invalid OHLC values.")


def _track_order_block_lifecycle(
    block: dict[str, Any],
    candles: list[dict[str, Any]],
) -> None:
    """Track mitigation, invalidation and separate retest episodes."""

    was_inside = False

    for index in range(block["confirmation_index"] + 1, len(candles)):
        candle = candles[index]

        close = float(candle["close"])
        high = float(candle["high"])
        low = float(candle["low"])

        if block["direction"] == "bullish":
            invalidated = close < block["zone_low"]
        else:
            invalidated = close > block["zone_high"]

        if invalidated:
            block["status"] = "invalidated"
            block["invalidation_index"] = index
            block["last_interaction_index"] = index
            break

        overlaps = (
            high >= block["zone_low"]
            and low <= block["zone_high"]
        )

        if overlaps and not was_inside:
            block["retest_count"] += 1
            block["last_interaction_index"] = index

            if block["status"] == "fresh":
                block["status"] = "mitigated"
                block["mitigated_index"] = index

        was_inside = overlaps


def detect_order_blocks(
    candles: list[dict[str, Any]],
    atr_period: int = 14,
    displacement_atr: float = MIN_DISPLACEMENT_ATR,
    confirmation_window: int = MAX_CONFIRMATION_CANDLES,
) -> list[dict[str, Any]]:
    """
    Detect bullish and bearish order blocks.

    A bullish order block is the last bearish candle before
    bullish displacement that closes above its high.

    A bearish order block is the last bullish candle before
    bearish displacement that closes below its low.

    BOS/CHOCH confirmation is not required.
    """

    _validate_candles(candles)

    if (
        isinstance(atr_period, bool)
        or not isinstance(atr_period, int)
        or atr_period < 1
    ):
        raise ValueError("atr_period must be a positive integer.")

    if (
        isinstance(displacement_atr, bool)
        or not isinstance(displacement_atr, (int, float))
        or not 0 < displacement_atr < float("inf")
    ):
        raise ValueError(
            "displacement_atr must be a positive finite number."
        )

    if (
        isinstance(confirmation_window, bool)
        or not isinstance(confirmation_window, int)
        or not 1 <= confirmation_window <= MAX_CONFIRMATION_CANDLES
    ):
        raise ValueError(
            "confirmation_window must be between 1 and 3."
        )

    atr_values = calculate_atr(candles, period=atr_period)

    order_blocks = []
    seen = set()

    for confirmation_index in range(1, len(candles)):
        previous_atr = atr_values[confirmation_index - 1]

        if previous_atr is None or previous_atr <= 0:
            continue

        displacement = candles[confirmation_index]

        open_price = float(displacement["open"])
        close = float(displacement["close"])
        body_size = abs(close - open_price)

        if body_size < float(previous_atr) * displacement_atr:
            continue

        direction = None

        if close > open_price:
            direction = "bullish"

        elif close < open_price:
            direction = "bearish"

        if direction is None:
            continue

        search_start = max(
            0,
            confirmation_index - confirmation_window,
        )

        origin_index = None

        for candidate_index in range(
            confirmation_index - 1,
            search_start - 1,
            -1,
        ):
            candidate = candles[candidate_index]

            if direction == "bullish":
                opposite = (
                    float(candidate["close"])
                    < float(candidate["open"])
                )
                closes_beyond = (
                    close > float(candidate["high"])
                )
            else:
                opposite = (
                    float(candidate["close"])
                    > float(candidate["open"])
                )
                closes_beyond = (
                    close < float(candidate["low"])
                )

            if opposite and closes_beyond:
                origin_index = candidate_index
                break

        if origin_index is None:
            continue

        key = (direction, origin_index)

        if key in seen:
            continue

        seen.add(key)

        origin = candles[origin_index]

        block = {
            "direction": direction,
            "type": f"{direction}_order_block",
            "origin_index": origin_index,
            "origin_timestamp": origin["timestamp"],
            "zone_low": float(origin["low"]),
            "zone_high": float(origin["high"]),
            "confirmation_index": confirmation_index,
            "confirmation_timestamp": displacement["timestamp"],
            "displacement_body": body_size,
            "atr_at_confirmation": float(previous_atr),
            "displacement_strength": (
                body_size / float(previous_atr)
            ),
            "status": "fresh",
            "mitigated_index": None,
            "invalidation_index": None,
            "retest_count": 0,
            "last_interaction_index": None,
        }

        _track_order_block_lifecycle(block, candles)

        order_blocks.append(block)

    order_blocks.sort(
        key=lambda block: block["confirmation_index"],
        reverse=True,
    )

    for block in order_blocks:
        block["age_candles"] = (
            len(candles) - 1 - block["confirmation_index"]
        )

    return order_blocks
