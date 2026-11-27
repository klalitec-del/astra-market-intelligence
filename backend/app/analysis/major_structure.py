from typing import Any

from app.analysis.market_structure import (
    validate_candle_data,
    validate_candle_order,
)
from app.analysis.volatility import calculate_atr
from app.analysis.liquidity_pools import detect_equal_liquidity_pools


def detect_major_swings(
    candles: list[dict[str, Any]],
    left_bars: int = 5,
    right_bars: int = 5,
    atr_period: int = 14,
    prominence_atr: float = 1.5,
) -> list[dict[str, Any]]:
    """
    Detect major swing highs and lows using a wider pivot window
    and an ATR-based prominence filter.

    A major swing is only returned after all right-hand
    confirmation candles have completed.
    """

    for name, value in (
        ("left_bars", left_bars),
        ("right_bars", right_bars),
        ("atr_period", atr_period),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")

    if (
        isinstance(prominence_atr, bool)
        or not isinstance(prominence_atr, (int, float))
        or not 0 < prominence_atr < float("inf")
    ):
        raise ValueError("prominence_atr must be a positive finite number.")

    if not isinstance(candles, list):
        raise ValueError("Candles must be provided as a list.")

    if not candles:
        return []

    validate_candle_order(candles)
    validate_candle_data(candles)

    atr_values = calculate_atr(candles, period=atr_period)

    swings = []

    for index in range(left_bars, len(candles) - right_bars):
        candle = candles[index]
        left = candles[index - left_bars:index]
        right = candles[index + 1:index + right_bars + 1]

        atr = atr_values[index]

        # No volatility measurement means prominence cannot
        # be evaluated reliably.
        if atr is None or atr <= 0:
            continue

        window = left + [candle] + right

        window_low = min(item["low"] for item in window)
        window_high = max(item["high"] for item in window)

        is_swing_high = all(
            candle["high"] > other["high"]
            for other in left + right
        )

        is_swing_low = all(
            candle["low"] < other["low"]
            for other in left + right
        )

        confirmed_at = index + right_bars

        if is_swing_high:
            prominence = candle["high"] - window_low
            prominence_ratio = prominence / atr

            if prominence_ratio >= prominence_atr:
                swings.append({
                    "type": "swing_high",
                    "index": index,
                    "confirmed_at_index": confirmed_at,
                    "timestamp": candle["timestamp"],
                    "price": candle["high"],
                    "atr": atr,
                    "prominence": prominence,
                    "prominence_atr": prominence_ratio,
                })

        if is_swing_low:
            prominence = window_high - candle["low"]
            prominence_ratio = prominence / atr

            if prominence_ratio >= prominence_atr:
                swings.append({
                    "type": "swing_low",
                    "index": index,
                    "confirmed_at_index": confirmed_at,
                    "timestamp": candle["timestamp"],
                    "price": candle["low"],
                    "atr": atr,
                    "prominence": prominence,
                    "prominence_atr": prominence_ratio,
                })

    return swings


def analyze_major_structure(
    candles: list[dict[str, Any]],
    left_bars: int = 5,
    right_bars: int = 5,
    atr_period: int = 14,
    prominence_atr: float = 1.5,
) -> dict[str, Any]:
    """
    Analyze major market structure independently of internal structure.

    Major swings become available only after their confirmation
    candles have closed. Structural breaks require a candle close
    beyond an available major swing level.
    """

    from app.analysis.market_structure import (
        classify_market_structure,
        get_structure_details,
    )

    major_swings = detect_major_swings(
        candles,
        left_bars=left_bars,
        right_bars=right_bars,
        atr_period=atr_period,
        prominence_atr=prominence_atr,
    )
   
    major_liquidity_pools = detect_equal_liquidity_pools(
        candles,
        major_swings,
    )
    classification = classify_market_structure(major_swings)
    structure_details = get_structure_details(major_swings)

    major_events = []
    broken_swing_keys = set()
    swept_swing_keys = set()

    available_highs = []
    available_lows = []

    trend = "neutral"

    protected_levels = {
        "protected_high": None,
        "protected_low": None,
    }
    pending_protected_level = None

    def update_protected_level(direction, breakout_index):
        nonlocal pending_protected_level

        if direction == "bullish":
            target_key = "protected_low"
            opposite_key = "protected_high"
            target_type = "swing_low"
        else:
            target_key = "protected_high"
            opposite_key = "protected_low"
            target_type = "swing_high"

        # Preserve the previous level's history.
        # An active opposite level is superseded by the new direction.
        previous_opposite = protected_levels[opposite_key]

        if (
            previous_opposite is not None
            and previous_opposite["status"] == "active"
        ):
            previous_opposite["status"] = "superseded"

        candidates = [
            swing for swing in major_swings
            if (
                swing["type"] == target_type
                and swing["index"] < breakout_index
                and (swing["type"], swing["index"])
                not in broken_swing_keys
            )
        ]

        candidate = (
            max(candidates, key=lambda swing: swing["index"])
            if candidates else None
        )

        pending_protected_level = None

        if candidate is None:
            protected_levels[target_key] = None
            return

        record = {
            "index": candidate["index"],
            "timestamp": candidate["timestamp"],
            "confirmed_at_index": candidate["confirmed_at_index"],
            "price": candidate["price"],
            "status": "active",
        }

        if candidate["confirmed_at_index"] < breakout_index:
            protected_levels[target_key] = record
        else:
            protected_levels[target_key] = None
            pending_protected_level = {
                "key": target_key,
                "swing": candidate,
            }

    for i, candle in enumerate(candles):
        if i == 0:
            continue

        previous_close = candles[i - 1]["close"]
        close = candle["close"]

        # Activate a pending level only after its confirmation candle.
        if (
            pending_protected_level is not None
            and pending_protected_level["swing"]["confirmed_at_index"] < i
        ):
            pending_swing = pending_protected_level["swing"]
            pending_key = pending_protected_level["key"]

            protected_levels[pending_key] = {
                "index": pending_swing["index"],
                "timestamp": pending_swing["timestamp"],
                "confirmed_at_index": pending_swing["confirmed_at_index"],
                "price": pending_swing["price"],
                "status": "active",
            }
            pending_protected_level = None

        # A candle close beyond a protected level invalidates it.
        protected_low = protected_levels["protected_low"]
        if (
            protected_low is not None
            and protected_low["status"] == "active"
            and close < protected_low["price"]
        ):
            protected_low["status"] = "broken"

        protected_high = protected_levels["protected_high"]
        if (
            protected_high is not None
            and protected_high["status"] == "active"
            and close > protected_high["price"]
        ):
            protected_high["status"] = "broken"

        active_highs = [
            swing for swing in available_highs
            if (
                (swing["type"], swing["index"])
                not in broken_swing_keys
                and swing["index"] < i
            )
        ]

        active_lows = [
            swing for swing in available_lows
            if (
                (swing["type"], swing["index"])
                not in broken_swing_keys
                and swing["index"] < i
            )
        ]

        high_level = (
            max(active_highs, key=lambda swing: swing["index"])
            if active_highs else None
        )

        low_level = (
            max(active_lows, key=lambda swing: swing["index"])
            if active_lows else None
        )

        broke_high = (
            high_level is not None
            and previous_close <= high_level["price"]
            and close > high_level["price"]
        )

        broke_low = (
            low_level is not None
            and previous_close >= low_level["price"]
            and close < low_level["price"]
        )

        if broke_high:
            if trend == "neutral":
                event_type = "BOS"
                event_classification = "initial_break"
            elif trend == "bearish":
                event_type = "CHOCH"
                event_classification = "reversal"
            else:
                event_type = "BOS"
                event_classification = "continuation"

            major_events.append({
                "type": event_type,
                "index": i,
                "classification": event_classification,
                "direction": "bullish",
                "timestamp": candle["timestamp"],
                "price": close,
                "level": high_level["price"],
                "level_timestamp": high_level["timestamp"],
                "explanation": (
                    f"Price closed above a confirmed major swing high "
                    f"at {high_level['price']}."
                ),
            })

            for swing in active_highs:
                if (
                    previous_close <= swing["price"]
                    and close > swing["price"]
                ):
                    broken_swing_keys.add(
                        (swing["type"], swing["index"])
                    )

            update_protected_level("bullish", i)
            trend = "bullish"

        elif broke_low:
            if trend == "neutral":
                event_type = "BOS"
                event_classification = "initial_break"
            elif trend == "bullish":
                event_type = "CHOCH"
                event_classification = "reversal"
            else:
                event_type = "BOS"
                event_classification = "continuation"

            major_events.append({
                "type": event_type,
                "index": i,
                "classification": event_classification,
                "direction": "bearish",
                "timestamp": candle["timestamp"],
                "price": close,
                "level": low_level["price"],
                "level_timestamp": low_level["timestamp"],
                "explanation": (
                    f"Price closed below a confirmed major swing low "
                    f"at {low_level['price']}."
                ),
            })

            for swing in active_lows:
                if (
                    previous_close >= swing["price"]
                    and close < swing["price"]
                ):
                    broken_swing_keys.add(
                        (swing["type"], swing["index"])
                    )

            update_protected_level("bearish", i)
            trend = "bearish"

        # A wick through a level followed by a close back inside
        # is recorded as a potential liquidity sweep.
        for swing in active_highs:
            swing_key = (swing["type"], swing["index"])

            if (
                swing_key not in swept_swing_keys
                and swing_key not in broken_swing_keys
                and candle["high"] > swing["price"]
                and close < swing["price"]
            ):
                major_events.append({
                    "type": "liquidity_sweep",
                    "direction": "above_high",
                    "timestamp": candle["timestamp"],
                    "price": candle["high"],
                    "level": swing["price"],
                    "level_timestamp": swing["timestamp"],
                    "confirmation": "candle_closed_back_below",
                    "explanation": (
                        "Price traded above a confirmed major swing high "
                        "and closed back below it."
                    ),
                })

                swept_swing_keys.add(swing_key)

        for swing in active_lows:
            swing_key = (swing["type"], swing["index"])

            if (
                swing_key not in swept_swing_keys
                and swing_key not in broken_swing_keys
                and candle["low"] < swing["price"]
                and close > swing["price"]
            ):
                major_events.append({
                    "type": "liquidity_sweep",
                    "direction": "below_low",
                    "timestamp": candle["timestamp"],
                    "price": candle["low"],
                    "level": swing["price"],
                    "level_timestamp": swing["timestamp"],
                    "confirmation": "candle_closed_back_above",
                    "explanation": (
                        "Price traded below a confirmed major swing low "
                        "and closed back above it."
                    ),
                })

                swept_swing_keys.add(swing_key)

        # Add newly confirmed swings after processing the
        # confirmation candle. They become usable next candle.
        newly_confirmed = [
            swing for swing in major_swings
            if swing["confirmed_at_index"] == i
        ]

        for swing in newly_confirmed:
            if swing["type"] == "swing_high":
                available_highs.append(swing)
            else:
                available_lows.append(swing)

    major_liquidity_levels = []

    for swing in major_swings:
        swing_key = (swing["type"], swing["index"])

        if swing_key in broken_swing_keys:
            status = "broken"
        elif swing_key in swept_swing_keys:
            status = "swept"
        else:
            status = "active"

        major_liquidity_levels.append({
            "type": swing["type"],
            "timestamp": swing["timestamp"],
            "price": swing["price"],
            "status": status,
        })

        

    return {
        "current_major_structural_direction": trend,
        "major_market_structure_classification": classification,
        "major_swings": major_swings,
        "major_events": major_events,
        "major_liquidity_levels": major_liquidity_levels,
        "major_liquidity_pools": major_liquidity_pools,
        "major_structure_details": structure_details,
        "protected_levels": protected_levels,
    }
