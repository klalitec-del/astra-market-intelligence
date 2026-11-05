from datetime import datetime
from typing import Any
import math
from numbers import Real


def validate_candle_order(
    candles: list[dict[str, Any]],
) -> None:
    """Reject candles that are not ordered oldest to newest."""

    timestamps = [candle["timestamp"] for candle in candles]

    if all(isinstance(timestamp, (int, float)) for timestamp in timestamps):
        normalized = timestamps
    else:
        try:
            normalized = [
                datetime.fromisoformat(
                    timestamp.replace("Z", "+00:00")
                )
                if isinstance(timestamp, str)
                else timestamp
                for timestamp in timestamps
            ]
        except (TypeError, ValueError) as error:
            raise ValueError(
                "Candle timestamps must be valid and chronological."
            ) from error

    for previous, current in zip(normalized, normalized[1:]):
        try:
            if current <= previous:
                raise ValueError(
                    "Candles must be in strictly chronological order "
                    "(oldest to newest), with no duplicate timestamps."
                )
        except TypeError as error:
            raise ValueError(
                "Candle timestamps must use compatible types and timezones."
            ) from error


def validate_candle_data(
    candles: list[dict[str, Any]],
) -> None:
    """Validate OHLC values for every candle."""

    required_prices = ("open", "high", "low", "close")

    for index, candle in enumerate(candles):
        prices = {}

        for field in required_prices:
            value = candle.get(field)

            if (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(value)
            ):
                raise ValueError(
                    f"Candle {index} has an invalid {field} price."
                )

            prices[field] = value

        if prices["high"] < max(prices.values()):
            raise ValueError(
                f"Candle {index} has an invalid high price."
            )

        if prices["low"] > min(prices.values()):
            raise ValueError(
                f"Candle {index} has an invalid low price."
            )



def classify_market_structure(
    swings: list[dict[str, Any]],
) -> str:
    """
    Classify market structure using confirmed swing highs and lows.

    Requires at least two swing highs and two swing lows.
    """
    swing_highs = [
        swing for swing in swings
        if swing["type"] == "swing_high"
    ]

    swing_lows = [
        swing for swing in swings
        if swing["type"] == "swing_low"
    ]

    if len(swing_highs) < 2 or len(swing_lows) < 2:
        return "insufficient"

    # Compare the two most recent confirmed swing highs.
    previous_high = swing_highs[-2]["price"]
    latest_high = swing_highs[-1]["price"]

    # Compare the two most recent confirmed swing lows.
    previous_low = swing_lows[-2]["price"]
    latest_low = swing_lows[-1]["price"]

    higher_highs = latest_high > previous_high
    higher_lows = latest_low > previous_low

    lower_highs = latest_high < previous_high
    lower_lows = latest_low < previous_low

    if higher_highs and higher_lows:
        return "bullish"

    if lower_highs and lower_lows:
        return "bearish"

    return "mixed"


def get_structure_details(
    swings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Explain the classification using the two latest confirmed swings."""

    swing_highs = [
        swing for swing in swings
        if swing["type"] == "swing_high"
    ]

    swing_lows = [
        swing for swing in swings
        if swing["type"] == "swing_low"
    ]

    if len(swing_highs) < 2 or len(swing_lows) < 2:
        return {
            "previous_swing_high": None,
            "latest_swing_high": None,
            "highs_direction": "insufficient",
            "previous_swing_low": None,
            "latest_swing_low": None,
            "lows_direction": "insufficient",
            "explanation": (
                "Not enough confirmed swing highs and lows "
                "to classify the market structure."
            ),
        }

    previous_high = swing_highs[-2]["price"]
    latest_high = swing_highs[-1]["price"]

    previous_low = swing_lows[-2]["price"]
    latest_low = swing_lows[-1]["price"]

    if latest_high > previous_high:
        highs_direction = "rising"
    elif latest_high < previous_high:
        highs_direction = "falling"
    else:
        highs_direction = "equal"

    if latest_low > previous_low:
        lows_direction = "rising"
    elif latest_low < previous_low:
        lows_direction = "falling"
    else:
        lows_direction = "equal"

    if highs_direction == "rising" and lows_direction == "rising":
        explanation = (
            "Both recent swing highs and swing lows are rising."
        )
    elif highs_direction == "falling" and lows_direction == "falling":
        explanation = (
            "Both recent swing highs and swing lows are falling."
        )
    else:
        explanation = (
            f"Recent swing highs are {highs_direction} and "
            f"recent swing lows are {lows_direction}. "
            "The structure is not clearly directional."
        )

    return {
        "previous_swing_high": previous_high,
        "latest_swing_high": latest_high,
        "highs_direction": highs_direction,
        "previous_swing_low": previous_low,
        "latest_swing_low": latest_low,
        "lows_direction": lows_direction,
        "explanation": explanation,
    }

def detect_swings(
    candles: list[dict[str, Any]],
    left_bars: int = 2,
    right_bars: int = 2,
) -> list[dict[str, Any]]:
    """
    Detect confirmed swing highs and lows.

    Defaults to a five-candle window:
    two candles on the left, the swing candle,
    and two candles on the right.
    """
    swings = []

    for i in range(left_bars, len(candles) - right_bars):
        candle = candles[i]

        left = candles[i - left_bars:i]
        right = candles[i + 1:i + right_bars + 1]

        is_swing_high = all(
            candle["high"] > other["high"]
            for other in left + right
        )

        is_swing_low = all(
            candle["low"] < other["low"]
            for other in left + right
        )

        confirmed_at = i + right_bars

        if is_swing_high:
            swings.append({
                "type": "swing_high",
                "index": i,
                "confirmed_at_index": confirmed_at,
                "timestamp": candle["timestamp"],
                "price": candle["high"],
            })

        if is_swing_low:
            swings.append({
                "type": "swing_low",
                "index": i,
                "confirmed_at_index": confirmed_at,
                "timestamp": candle["timestamp"],
                "price": candle["low"],
            })

    return swings


def analyze_structure(
    candles: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Analyze confirmed swings, structural breaks,
    potential changes of character, and liquidity sweeps.

    Assumption: candles are chronological and represent
    completed candles.
    """
    if len(candles) < 10:
        raise ValueError(
            "At least 10 candles are required for analysis."
        )
    validate_candle_order(candles)
    validate_candle_data(candles)

    swings = detect_swings(candles)

    market_structure_classification = classify_market_structure(swings)
    structure_details = get_structure_details(swings)
    events = []
    broken_swing_keys = set()
    swept_swing_keys = set()

    available_highs = []
    available_lows = []

    trend = "neutral"

    for i, candle in enumerate(candles):
        # A swing becomes available only after its
        # right-hand confirmation candles have closed.


        if i == 0:
            continue

        previous_close = candles[i - 1]["close"]
        close = candle["close"]

        # Use the most recent confirmed, unbroken swing
        # as the candidate structural level.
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
            max(active_highs, key=lambda s: s["index"])
            if active_highs else None
        )

        low_level = (
            max(active_lows, key=lambda s: s["index"])
            if active_lows else None
        )

        # A structural break requires a candle close
        # across a confirmed swing level.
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
                classification = "initial_break"
            elif trend == "bearish":
                event_type = "CHOCH"
                classification = "reversal"
            else:
                event_type = "BOS"
                classification = "continuation"

            events.append({
                "type": event_type,
                "classification": classification,
                "direction": "bullish",
                "timestamp": candle["timestamp"],
                "price": close,
                "level": high_level["price"],
                "level_timestamp": high_level["timestamp"],
                "explanation": (
                    f"Price closed above a confirmed swing high "
                    f"at {high_level['price']}. "
                    + (
                        "This is the first detected bullish "
                        "structural break."
                        if classification == "initial_break"
                        else (
                            "This break opposes the previous "
                            "bearish structure."
                            if classification == "reversal"
                            else "This confirms bullish structural "
                            "continuation."
                        )
                    )
                ),
            })

            # Mark every previously confirmed swing high
            # crossed by this candle as broken.
            for swing in active_highs:
                if (
                    previous_close <= swing["price"]
                    and close > swing["price"]
                ):
                    broken_swing_keys.add(
                        (swing["type"], swing["index"])
                    )

            trend = "bullish"

        elif broke_low:
            if trend == "neutral":
                event_type = "BOS"
                classification = "initial_break"
            elif trend == "bullish":
                event_type = "CHOCH"
                classification = "reversal"
            else:
                event_type = "BOS"
                classification = "continuation"

            events.append({
                "type": event_type,
                "classification": classification,
                "direction": "bearish",
                "timestamp": candle["timestamp"],
                "price": close,
                "level": low_level["price"],
                "level_timestamp": low_level["timestamp"],
                "explanation": (
                    f"Price closed below a confirmed swing low "
                    f"at {low_level['price']}. "
                    + (
                        "This is the first detected bearish "
                        "structural break."
                        if classification == "initial_break"
                        else (
                            "This break opposes the previous "
                            "bullish structure."
                            if classification == "reversal"
                            else "This confirms bearish structural "
                            "continuation."
                        )
                    )
                ),
            })

            # Mark every previously confirmed swing low
            # crossed by this candle as broken.
            for swing in active_lows:
                if (
                    previous_close >= swing["price"]
                    and close < swing["price"]
                ):
                    broken_swing_keys.add(
                        (swing["type"], swing["index"])
                    )

            trend = "bearish"

        # A potential sweep occurs when the wick passes a
        # level but the candle closes back across it.
        # This does not prove that institutional liquidity
        # was taken.
        for swing in active_highs:
            swing_key = (swing["type"], swing["index"])

            if (
                swing_key not in swept_swing_keys
                and swing_key not in broken_swing_keys
                and candle["high"] > swing["price"]
                and close < swing["price"]
            ):
                events.append({
                    "type": "liquidity_sweep",
                    "direction": "above_high",
                    "timestamp": candle["timestamp"],
                    "price": candle["high"],
                    "level": swing["price"],
                    "level_timestamp": swing["timestamp"],
                    "confirmation": "candle_closed_back_below",
                    "explanation": (
                        "Price traded above a confirmed swing high "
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
                events.append({
                    "type": "liquidity_sweep",
                    "direction": "below_low",
                    "timestamp": candle["timestamp"],
                    "price": candle["low"],
                    "level": swing["price"],
                    "level_timestamp": swing["timestamp"],
                    "confirmation": "candle_closed_back_above",
                    "explanation": (
                        "Price traded below a confirmed swing low "
                        "and closed back above it."
                    ),
                })

                swept_swing_keys.add(swing_key)

        # Make swings available only after processing the
        # candle that confirms them.
                # Make swings available after the confirmation candle
        # has been processed. They can first be used on the
        # following candle.
        newly_confirmed = [
            swing for swing in swings
            if swing["confirmed_at_index"] == i
        ]

        for swing in newly_confirmed:
            if swing["type"] == "swing_high":
                available_highs.append(swing)
            else:
                available_lows.append(swing)

    # Build the remaining potential liquidity map.
    liquidity_levels = []

    for swing in swings:
        swing_key = (swing["type"], swing["index"])

        if swing_key in broken_swing_keys:
            status = "broken"
        elif swing_key in swept_swing_keys:
            status = "swept"
        else:
            status = "active"

        liquidity_levels.append({
            "type": swing["type"],
            "timestamp": swing["timestamp"],
            "price": swing["price"],
            "status": status,
        })

    return {
    "candles_analyzed": len(candles),
    "current_structural_direction": trend,
    "market_structure_classification": market_structure_classification,
    "swings": swings,
    "events": events,
    "liquidity_levels": liquidity_levels,
    "structure_details": structure_details,
}
