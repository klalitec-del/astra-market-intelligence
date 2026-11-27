from typing import Any

from app.analysis.volatility import calculate_atr


MAX_BASE_CANDLES = 6
MAX_DEPARTURE_CANDLES = 3
MAX_BASE_BODY_ATR = 0.5
MAX_BASE_RANGE_ATR = 1.5
MIN_DISPLACEMENT_ATR = 1.0


def _is_base_candle(
    candle: dict[str, Any],
    atr: float | None,
) -> bool:
    """Determine whether a candle qualifies as part of a base."""

    if atr is None or atr <= 0:
        return False

    body = abs(float(candle["close"]) - float(candle["open"]))
    candle_range = float(candle["high"]) - float(candle["low"])

    return (
        body <= atr * MAX_BASE_BODY_ATR
        and candle_range <= atr * MAX_BASE_RANGE_ATR
    )


def _find_zones(
    candles: list[dict[str, Any]],
    atr_values: list[float | None],
) -> list[dict[str, Any]]:
    """Find demand and supply zones confirmed by displacement."""

    zones = []
    seen = set()

    for confirmation_index in range(len(candles)):
        previous_index = confirmation_index - 1

        if previous_index < 0:
            continue

        confirmation_atr = atr_values[previous_index]

        if confirmation_atr is None or confirmation_atr <= 0:
            continue

        departure = candles[confirmation_index]

        displacement_body = abs(
            float(departure["close"]) - float(departure["open"])
        )

        if displacement_body < confirmation_atr * MIN_DISPLACEMENT_ATR:
            continue

        # The base must finish 1–3 candles before departure.
        for gap in range(1, MAX_DEPARTURE_CANDLES + 1):
            base_end = confirmation_index - gap

            if base_end < 0:
                continue

            # Try base lengths from one to six candles.
            for base_length in range(MAX_BASE_CANDLES, 0, -1):
                base_start = base_end - base_length + 1

                if base_start < 0:
                    continue

                base = candles[base_start:base_end + 1]

                if not all(
                    _is_base_candle(candle, atr_values[index])
                    for index, candle in enumerate(
                        candles[base_start:base_end + 1],
                        start=base_start,
                    )
                ):
                    continue

                zone_low = min(float(candle["low"]) for candle in base)
                zone_high = max(float(candle["high"]) for candle in base)

                # Reject unusually wide bases.
                base_atrs = [
                    atr_values[index]
                    for index in range(base_start, base_end + 1)
                ]

                if any(value is None or value <= 0 for value in base_atrs):
                    continue

                average_base_atr = sum(base_atrs) / len(base_atrs)

                if zone_high - zone_low > average_base_atr * MAX_BASE_RANGE_ATR:
                    continue

                direction = None

                if (
                    float(departure["close"]) > zone_high
                    and float(departure["close"]) > float(departure["open"])
                ):
                    direction = "demand"

                elif (
                    float(departure["close"]) < zone_low
                    and float(departure["close"]) < float(departure["open"])
                ):
                    direction = "supply"

                if direction is None:
                    continue

                key = (direction, confirmation_index)

                if key in seen:
                    continue

                seen.add(key)

                zones.append({
                    "type": direction,
                    "base_start_index": base_start,
                    "base_end_index": base_end,
                    "formation_timestamp": candles[base_start]["timestamp"],
                    "base_end_timestamp": candles[base_end]["timestamp"],
                    "zone_low": round(zone_low, 8),
                    "zone_high": round(zone_high, 8),
                    "zone_width": round(zone_high - zone_low, 8),
                    "confirmation_index": confirmation_index,
                    "confirmation_timestamp": departure["timestamp"],
                    "displacement_body": round(displacement_body, 8),
                    "atr_at_confirmation": round(confirmation_atr, 8),
                    "displacement_strength": round(
                        displacement_body / confirmation_atr, 4
                    ),
                    "status": "fresh",
                    "mitigated_index": None,
                    "invalidation_index": None,
                    "retest_count": 0,
                    "last_interaction_index": None,
                })

    return zones


def _track_zone_lifecycle(
    zone: dict[str, Any],
    candles: list[dict[str, Any]],
) -> None:
    """Track mitigation, invalidation, and independent retest episodes."""

    was_inside = False

    for index in range(zone["confirmation_index"] + 1, len(candles)):
        candle = candles[index]

        close = float(candle["close"])
        high = float(candle["high"])
        low = float(candle["low"])

        if zone["type"] == "demand":
            invalidated = close < zone["zone_low"]
        else:
            invalidated = close > zone["zone_high"]

        # Invalidation takes priority over mitigation.
        if invalidated:
            zone["status"] = "invalidated"
            zone["invalidation_index"] = index
            zone["last_interaction_index"] = index
            break

        overlaps_zone = (
            high >= zone["zone_low"]
            and low <= zone["zone_high"]
        )

        if overlaps_zone and not was_inside:
            zone["retest_count"] += 1
            zone["last_interaction_index"] = index

            if zone["status"] == "fresh":
                zone["status"] = "mitigated"
                zone["mitigated_index"] = index

        was_inside = overlaps_zone


def analyze_supply_demand(
    candles: list[dict[str, Any]],
    atr_period: int = 14,
) -> dict[str, Any]:
    """
    Detect supply and demand zones using consolidation and displacement.

    A demand zone forms when a small base is followed by strong
    bullish displacement closing above the base.

    A supply zone forms when a small base is followed by strong
    bearish displacement closing below the base.

    Structural BOS/CHOCH confirmation is not required.
    """

    atr_values = calculate_atr(candles, period=atr_period)

    if not candles or all(value is None for value in atr_values):
        return {
            "candles_analyzed": len(candles),
            "total_zones": 0,
            "demand_zones": [],
            "supply_zones": [],
            "zones": [],
        }

    zones = _find_zones(candles, atr_values)

    for zone in zones:
        _track_zone_lifecycle(zone, candles)

    # Most recently confirmed zones appear first.
    zones.sort(
        key=lambda zone: zone["confirmation_index"],
        reverse=True,
    )

    demand_zones = [
        zone for zone in zones
        if zone["type"] == "demand"
    ]

    supply_zones = [
        zone for zone in zones
        if zone["type"] == "supply"
    ]

    for zone in zones:
        zone["age_candles"] = (
            len(candles) - 1 - zone["confirmation_index"]
        )

    return {
        "candles_analyzed": len(candles),
        "total_zones": len(zones),
        "demand_zones": demand_zones,
        "supply_zones": supply_zones,
        "zones": zones,
    }
