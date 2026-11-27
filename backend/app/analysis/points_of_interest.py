from typing import Any

from app.analysis.volatility import calculate_atr


def detect_points_of_interest(
    candles: list[dict[str, Any]],
    events: list[dict[str, Any]],
    atr_period: int = 14,
    displacement_atr: float = 1.0,
    origin_lookback: int = 10,
    close_position_threshold: float = 0.25,
) -> list[dict[str, Any]]:
    """
    Detect bullish and bearish points of interest from confirmed
    BOS and CHOCH events.

    A bullish POI is the last bearish candle before a qualifying
    bullish displacement and structural break.

    A bearish POI is the last bullish candle before a qualifying
    bearish displacement and structural break.

    POI lifecycle begins on the structural-break candle.
    Only subsequent candles can mitigate or invalidate a POI.
    """

    if not isinstance(candles, list):
        raise ValueError("Candles must be provided as a list.")

    if not isinstance(events, list):
        raise ValueError("Events must be provided as a list.")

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
        isinstance(origin_lookback, bool)
        or not isinstance(origin_lookback, int)
        or origin_lookback < 1
    ):
        raise ValueError(
            "origin_lookback must be a positive integer."
        )

    if (
        isinstance(close_position_threshold, bool)
        or not isinstance(close_position_threshold, (int, float))
        or not 0 < close_position_threshold < 0.5
    ):
        raise ValueError(
            "close_position_threshold must be between 0 and 0.5."
        )

    atr_values = calculate_atr(candles, period=atr_period)

    points_of_interest = []

    structural_events = [
        event for event in events
        if event.get("type") in {"BOS", "CHOCH"}
    ]

    structural_events.sort(key=lambda event: event.get("index", -1))

    for event in structural_events:
        if "index" not in event:
            raise ValueError(
                "Every BOS/CHOCH event must contain a candle index."
            )

        break_index = event["index"]

        if (
            isinstance(break_index, bool)
            or not isinstance(break_index, int)
            or not 0 <= break_index < len(candles)
        ):
            raise ValueError(
                "Structural event indices must reference valid candles."
            )

        direction = event.get("direction")

        if direction not in {"bullish", "bearish"}:
            raise ValueError(
                "BOS/CHOCH events must have a valid direction."
            )

        # The previous candle's ATR is used so that the
        # displacement candle does not inflate its own threshold.
        if break_index == 0:
            continue

        previous_atr = atr_values[break_index - 1]

        if previous_atr is None or previous_atr <= 0:
            continue

        displacement_candle = candles[break_index]

        open_price = displacement_candle["open"]
        high = displacement_candle["high"]
        low = displacement_candle["low"]
        close = displacement_candle["close"]

        candle_range = high - low
        body_size = abs(close - open_price)

        if candle_range <= 0:
            continue

        minimum_body = float(previous_atr) * displacement_atr

        if body_size < minimum_body:
            continue

        close_position = (close - low) / candle_range

        if direction == "bullish":
            if close <= open_price:
                continue

            if close_position < 1 - close_position_threshold:
                continue

            origin_is_opposite = lambda candle: (
                candle["close"] < candle["open"]
            )

            invalidation_price_key = "low"

        else:
            if close >= open_price:
                continue

            if close_position > close_position_threshold:
                continue

            origin_is_opposite = lambda candle: (
                candle["close"] > candle["open"]
            )

            invalidation_price_key = "high"

        # Find the nearest opposite-coloured candle before
        # the structural-break candle.
        search_start = max(0, break_index - origin_lookback)

        origin_index = None

        for candidate_index in range(
            break_index - 1,
            search_start - 1,
            -1,
        ):
            if origin_is_opposite(candles[candidate_index]):
                origin_index = candidate_index
                break

        if origin_index is None:
            continue

        origin = candles[origin_index]

        poi = {
            "direction": direction,
            "type": (
                "bullish_poi"
                if direction == "bullish"
                else "bearish_poi"
            ),
            "origin_index": origin_index,
            "origin_timestamp": origin["timestamp"],
            "zone_low": origin["low"],
            "zone_high": origin["high"],
            "confirmed_at_index": break_index,
            "confirmed_at_timestamp": displacement_candle["timestamp"],
            "confirmation_event": event["type"],
            "confirmation_classification": event.get("classification"),
            "break_price": close,
            "break_level": event.get("level"),
            "displacement": {
                "body_size": body_size,
                "atr": float(previous_atr),
                "body_atr_ratio": body_size / float(previous_atr),
                "close_position": close_position,
            },
            "status": "fresh",
            "mitigated_at_index": None,
            "mitigated_at_timestamp": None,
            "invalidated_at_index": None,
            "invalidated_at_timestamp": None,
            "invalidation_price": origin[invalidation_price_key],
        }

        # Start lifecycle tracking strictly after confirmation.
        for lifecycle_index in range(break_index + 1, len(candles)):
            lifecycle_candle = candles[lifecycle_index]

            lifecycle_close = lifecycle_candle["close"]

            if direction == "bullish":
                invalidated = (
                    lifecycle_close < poi["zone_low"]
                )
            else:
                invalidated = (
                    lifecycle_close > poi["zone_high"]
                )

            # Invalidation takes priority over mitigation.
            if invalidated:
                poi["status"] = "invalidated"
                poi["invalidated_at_index"] = lifecycle_index
                poi["invalidated_at_timestamp"] = (
                    lifecycle_candle["timestamp"]
                )
                break

            overlaps_zone = (
                lifecycle_candle["low"] <= poi["zone_high"]
                and lifecycle_candle["high"] >= poi["zone_low"]
            )

            if overlaps_zone and poi["status"] == "fresh":
                poi["status"] = "mitigated"
                poi["mitigated_at_index"] = lifecycle_index
                poi["mitigated_at_timestamp"] = (
                    lifecycle_candle["timestamp"]
                )

        points_of_interest.append(poi)

    return points_of_interest
