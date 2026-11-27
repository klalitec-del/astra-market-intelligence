from typing import Any
import math


def _validate_percentage(value: float, name: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
        or value >= 1
    ):
        raise ValueError(
            f"{name} must be greater than 0 and less than 1."
        )


def _no_setup(reason: str) -> dict[str, Any]:
    return {
        "setup_found": False,
        "status": "no_setup",
        "reason": reason,
        "setup": None,
    }



def _find_entry_zone_pois(
    multi_timeframe_analysis: dict[str, Any],
    poi_key: str,
    expected_direction: str,
    entry_lower: float,
    entry_upper: float,
) -> list[dict[str, Any]]:
    """Find valid directional POIs overlapping the proposed entry zone."""

    poi_timeframes = multi_timeframe_analysis.get(poi_key, {})

    if not isinstance(poi_timeframes, dict):
        return []

    matches = []
    timeframe_order = ("1D", "4H", "1H", "15M")

    for timeframe in timeframe_order:
        timeframe_pois = poi_timeframes.get(timeframe, [])

        if not isinstance(timeframe_pois, list):
            continue

        for poi in timeframe_pois:
            if not isinstance(poi, dict):
                continue

            if poi.get("direction") != expected_direction:
                continue

            if poi.get("status") not in ("fresh", "mitigated"):
                continue

            zone_low = poi.get("zone_low")
            zone_high = poi.get("zone_high")

            if (
                isinstance(zone_low, bool)
                or isinstance(zone_high, bool)
                or not isinstance(zone_low, (int, float))
                or not isinstance(zone_high, (int, float))
                or not math.isfinite(zone_low)
                or not math.isfinite(zone_high)
                or zone_low >= zone_high
            ):
                continue

            if zone_low <= entry_upper and zone_high >= entry_lower:
                matches.append({
                    "timeframe": timeframe,
                    "direction": expected_direction,
                    "status": poi["status"],
                    "zone_low": round(zone_low, 8),
                    "zone_high": round(zone_high, 8),
                    "origin_timestamp": poi.get("origin_timestamp"),
                    "confirmed_at_timestamp": poi.get(
                        "confirmed_at_timestamp"
                    ),
                    "confirmation_event": poi.get("confirmation_event"),
                })

    matches.sort(
        key=lambda item: (
            item["status"] != "fresh",
            timeframe_order.index(item["timeframe"]),
        )
    )

    return matches

def _find_entry_zone_order_blocks(
    multi_timeframe_analysis: dict[str, Any],
    expected_direction: str,
    entry_lower: float,
    entry_upper: float,
) -> list[dict[str, Any]]:
    """Find valid directional order blocks overlapping the entry zone."""

    order_block_timeframes = multi_timeframe_analysis.get(
        "order_block_analyses", {}
    )

    if not isinstance(order_block_timeframes, dict):
        return []

    matches = []
    timeframe_order = ("1D", "4H", "1H", "15M")

    for timeframe in timeframe_order:
        timeframe_blocks = order_block_timeframes.get(timeframe, [])

        if not isinstance(timeframe_blocks, list):
            continue

        for block in timeframe_blocks:
            if not isinstance(block, dict):
                continue

            if block.get("direction") != expected_direction:
                continue

            if block.get("status") not in ("fresh", "mitigated"):
                continue

            zone_low = block.get("zone_low")
            zone_high = block.get("zone_high")

            if (
                isinstance(zone_low, bool)
                or isinstance(zone_high, bool)
                or not isinstance(zone_low, (int, float))
                or not isinstance(zone_high, (int, float))
                or not math.isfinite(zone_low)
                or not math.isfinite(zone_high)
                or zone_low >= zone_high
            ):
                continue

            if zone_low <= entry_upper and zone_high >= entry_lower:
                matches.append({
                    "timeframe": timeframe,
                    "direction": expected_direction,
                    "status": block["status"],
                    "zone_low": round(zone_low, 8),
                    "zone_high": round(zone_high, 8),
                    "origin_timestamp": block.get("origin_timestamp"),
                    "confirmation_timestamp": block.get(
                        "confirmation_timestamp"
                    ),
                    "retest_count": block.get("retest_count", 0),
                    "age_candles": block.get("age_candles"),
                    "displacement_strength": block.get(
                        "displacement_strength"
                    ),
                })

    matches.sort(
        key=lambda item: (
            item["status"] != "fresh",
            timeframe_order.index(item["timeframe"]),
        )
    )

    return matches


def generate_trade_setup(
    multi_timeframe_analysis: dict[str, Any],
    support_resistance_analysis: dict[str, Any],
    current_price: float,
    min_risk_reward: float = 2.0,
    zone_proximity_pct: float = 0.002,
    stop_buffer_pct: float = 0.001,
) -> dict[str, Any]:
    """
    Generate one rule-based trade setup from existing analyses.

    The function does not execute trades or predict profitability.
    """

    if (
        isinstance(current_price, bool)
        or not isinstance(current_price, (int, float))
        or not math.isfinite(current_price)
        or current_price <= 0
    ):
        raise ValueError("current_price must be a positive finite number.")

    if (
        isinstance(min_risk_reward, bool)
        or not isinstance(min_risk_reward, (int, float))
        or not math.isfinite(min_risk_reward)
        or min_risk_reward <= 0
    ):
        raise ValueError("min_risk_reward must be a positive finite number.")

    _validate_percentage(zone_proximity_pct, "zone_proximity_pct")
    _validate_percentage(stop_buffer_pct, "stop_buffer_pct")

    bias = multi_timeframe_analysis.get("higher_timeframe_bias")
    alignment = multi_timeframe_analysis.get("alignment")

    if bias not in ("bullish", "bearish"):
        return _no_setup(
            "Higher-timeframe bias is not clearly bullish or bearish."
        )

    if alignment != "fully_aligned":
        return _no_setup(
            "All timeframes must be fully aligned before a setup is considered."
        )

    timeframe_analyses = multi_timeframe_analysis.get(
        "timeframe_analyses", {}
    )
    fifteen_minute_analysis = timeframe_analyses.get("15M")

    if not isinstance(fifteen_minute_analysis, dict):
        return _no_setup("15M structural analysis is unavailable.")

    events = fifteen_minute_analysis.get("events", [])

    # Only BOS and CHOCH events count as structural confirmation.
    # Liquidity sweeps must not hide an earlier structural event.
    structural_events = [
        event
        for event in events
        if event.get("type") in ("BOS", "CHOCH")
    ]

    if not structural_events:
        return _no_setup("No confirmed 15M structural event was found.")

    latest_event = structural_events[-1]

    expected_direction = bias

    if latest_event.get("direction") != expected_direction:
        return _no_setup(
            "The latest 15M structural event does not agree "
            "with the higher-timeframe bias."
        )

    zones = support_resistance_analysis.get("zones", [])

    if not isinstance(zones, list):
        raise ValueError("Support/resistance zones must be a list.")

    active_zones = [
        zone for zone in zones
        if zone.get("status") == "active"
        and isinstance(zone.get("lower_bound"), (int, float))
        and isinstance(zone.get("upper_bound"), (int, float))
        and zone["lower_bound"] < zone["upper_bound"]
    ]

    if bias == "bullish":
        entry_type = "support"
        target_type = "resistance"
    else:
        entry_type = "resistance"
        target_type = "support"

    entry_candidates = [
        zone for zone in active_zones
        if zone.get("type") == entry_type
    ]

    target_candidates = [
        zone for zone in active_zones
        if zone.get("type") == target_type
    ]

    proximity_distance = current_price * zone_proximity_pct

    if bias == "bullish":
        nearby_entries = [
            zone for zone in entry_candidates
            if zone["lower_bound"] <= current_price
            and current_price - zone["upper_bound"] <= proximity_distance
        ]
    else:
        nearby_entries = [
            zone for zone in entry_candidates
            if zone["upper_bound"] >= current_price
            and zone["lower_bound"] - current_price <= proximity_distance
        ]

    if not nearby_entries:
        return _no_setup(
            f"No active {entry_type} zone is close enough to current price."
        )

    entry_zone = min(
        nearby_entries,
        key=lambda zone: abs(current_price - zone["midpoint"]),
    )

    entry_price = (
        entry_zone["lower_bound"] + entry_zone["upper_bound"]
    ) / 2

    if bias == "bullish":
        possible_targets = [
            zone for zone in target_candidates
            if zone["lower_bound"] > entry_price
        ]

        if not possible_targets:
            return _no_setup(
                "No active resistance zone is available above the entry."
            )

        target_zone = min(
            possible_targets,
            key=lambda zone: zone["lower_bound"],
        )

        stop_loss = (
            entry_zone["lower_bound"]
            - current_price * stop_buffer_pct
        )
        take_profit = target_zone["lower_bound"]

        risk = entry_price - stop_loss
        reward = take_profit - entry_price
        direction = "BUY"

    else:
        possible_targets = [
            zone for zone in target_candidates
            if zone["upper_bound"] < entry_price
        ]

        if not possible_targets:
            return _no_setup(
                "No active support zone is available below the entry."
            )

        target_zone = max(
            possible_targets,
            key=lambda zone: zone["upper_bound"],
        )

        stop_loss = (
            entry_zone["upper_bound"]
            + current_price * stop_buffer_pct
        )
        take_profit = target_zone["upper_bound"]

        risk = stop_loss - entry_price
        reward = entry_price - take_profit
        direction = "SELL"

    if risk <= 0 or reward <= 0:
        return _no_setup(
            "The calculated entry, stop loss, and target do not "
            "produce a valid trade structure."
        )

    risk_reward_ratio = reward / risk

    if risk_reward_ratio < min_risk_reward:
        return _no_setup(
            f"Risk/reward ratio is below the required "
            f"{min_risk_reward}:1."
        )

    internal_poi_matches = _find_entry_zone_pois(
        multi_timeframe_analysis,
        "internal_points_of_interest",
        bias,
        entry_zone["lower_bound"],
        entry_zone["upper_bound"],
    )

    major_poi_matches = _find_entry_zone_pois(
        multi_timeframe_analysis,
        "major_points_of_interest",
        bias,
        entry_zone["lower_bound"],
        entry_zone["upper_bound"],
    )
    order_block_matches = _find_entry_zone_order_blocks(
        multi_timeframe_analysis,
        bias,
        entry_zone["lower_bound"],
        entry_zone["upper_bound"],
    )
    return {
        "setup_found": True,
        "status": "candidate",
        "reason": (
            "Higher-timeframe alignment, 15M structural confirmation, "
            "and an active nearby entry zone agree."
        ),
        "setup": {
            "direction": direction,
            "entry_zone": {
                "lower_bound": round(entry_zone["lower_bound"], 8),
                "upper_bound": round(entry_zone["upper_bound"], 8),
                "midpoint": round(entry_price, 8),
            },
            "current_price": round(current_price, 8),
            "stop_loss": round(stop_loss, 8),
            "take_profit": round(take_profit, 8),
            "risk": round(risk, 8),
            "reward": round(reward, 8),
            "risk_reward_ratio": round(risk_reward_ratio, 2),
            "minimum_risk_reward": min_risk_reward,
            "confirmation_event": {
                "type": latest_event["type"],
                "direction": latest_event["direction"],
                "timestamp": latest_event.get("timestamp"),
                "price": latest_event.get("price"),
            },
            "entry_zone_type": entry_type,
            "target_zone_type": target_type,
            "poi_confluence": {
                "internal": internal_poi_matches,
                "major": major_poi_matches,
                "has_internal_overlap": bool(internal_poi_matches),
                "has_major_overlap": bool(major_poi_matches),
            },
            "order_block_confluence": {
                "blocks": order_block_matches,
                "has_overlap": bool(order_block_matches),
            },
        },
    }
