from typing import Any

from app.analysis.market_structure import (
    detect_swings,
    validate_candle_data,
    validate_candle_order,
)


def _cluster_swings(
    swings: list[dict[str, Any]],
    tolerance_pct: float,
) -> list[list[dict[str, Any]]]:
    """
    Group nearby swings of the same type.

    A cluster's total price range must remain within
    tolerance_pct of its midpoint.

    This prevents gradual cluster expansion (cluster drift).
    Support and resistance are always clustered separately.
    """

    clusters = []

    for swing_type in ("swing_high", "swing_low"):
        typed_swings = sorted(
            [
                swing for swing in swings
                if swing["type"] == swing_type
            ],
            key=lambda swing: swing["price"],
        )

        current_cluster = []

        for swing in typed_swings:
            if not current_cluster:
                current_cluster.append(swing)
                continue

            cluster_prices = [
                item["price"] for item in current_cluster
            ]

            lowest_price = min(cluster_prices)
            highest_price = max(cluster_prices)

            proposed_low = min(
                lowest_price,
                swing["price"],
            )

            proposed_high = max(
                highest_price,
                swing["price"],
            )

            proposed_midpoint = (
                proposed_low + proposed_high
            ) / 2

            price_range_pct = (
                (proposed_high - proposed_low)
                / abs(proposed_midpoint)
                if proposed_midpoint != 0
                else float("inf")
            )

            if price_range_pct <= tolerance_pct:
                current_cluster.append(swing)
            else:
                clusters.append(current_cluster)
                current_cluster = [swing]

        if current_cluster:
            clusters.append(current_cluster)

    return clusters


def _calculate_zone_status(
    candles: list[dict[str, Any]],
    zone_type: str,
    lower_bound: float,
    upper_bound: float,
    confirmed_at_index: int,
) -> dict[str, Any]:
    """
    Track a zone's lifecycle.

    Active zone:
        Count independent price-entry episodes.

    Broken zone:
        A break requires two consecutive closes beyond
        the relevant outer boundary.

    Retest:
        After a confirmed break, count subsequent
        independent entries into the zone.

    Successful retest:
        Resistance broken upward:
            Price revisits the zone and closes above it.

        Support broken downward:
            Price revisits the zone and closes below it.

    Freshness measurements:
        Track zone age and the most recent price interaction.
    """

    touches = 0
    retest_count = 0
    successful_retests = 0

    last_touch_index = None
    last_retest_index = None

    was_inside = False
    retest_episode_successful = False

    consecutive_closes_beyond = 0

    status = "active"
    role = zone_type
    broken_at_index = None

    # Phase 1: Track the original active zone.
    for index in range(confirmed_at_index + 1, len(candles)):
        candle = candles[index]

        inside_zone = (
            candle["high"] >= lower_bound
            and candle["low"] <= upper_bound
        )

        if inside_zone:
            last_touch_index = index

            if not was_inside:
                touches += 1

        was_inside = inside_zone

        if zone_type == "resistance":
            closed_beyond = candle["close"] > upper_bound
        else:
            closed_beyond = candle["close"] < lower_bound

        if closed_beyond:
            consecutive_closes_beyond += 1
        else:
            consecutive_closes_beyond = 0

        if consecutive_closes_beyond >= 2:
            status = "broken"
            broken_at_index = index

            if zone_type == "support":
                role = "potential_resistance"
            else:
                role = "potential_support"

            break

    # Phase 2: Track retests after the confirmed break.
    if broken_at_index is not None:

        was_inside = False
        retest_episode_successful = False

        for index in range(broken_at_index + 1, len(candles)):
            candle = candles[index]

            inside_zone = (
                candle["high"] >= lower_bound
                and candle["low"] <= upper_bound
            )

            # Record the latest interaction with the zone.
            if inside_zone:
                last_touch_index = index
                last_retest_index = index

                # Count a new retest only when price
                # enters after previously being outside.
                if not was_inside:
                    retest_count += 1
                    retest_episode_successful = False

            if inside_zone:

                if zone_type == "support":
                    # Support broke downward.
                    # A successful retest closes below
                    # the zone's lower boundary.
                    successful = candle["close"] < lower_bound

                else:
                    # Resistance broke upward.
                    # A successful retest closes above
                    # the zone's upper boundary.
                    successful = candle["close"] > upper_bound

                if successful and not retest_episode_successful:
                    successful_retests += 1
                    retest_episode_successful = True

            was_inside = inside_zone

        # Upgrade the role after at least one
        # successful retest.
        if successful_retests > 0:
            if zone_type == "support":
                role = "resistance"
            else:
                role = "support"

    # Phase 3: Calculate zone freshness measurements.
    current_index = len(candles) - 1

    age_in_candles = current_index - confirmed_at_index

    candles_since_last_touch = (
        current_index - last_touch_index
        if last_touch_index is not None
        else None
    )

    candles_since_last_retest = (
        current_index - last_retest_index
        if last_retest_index is not None
        else None
    )

    return {
        "status": status,
        "touch_count": touches,
        "broken_at_index": broken_at_index,
        "retest_count": retest_count,
        "successful_retests": successful_retests,
        "role": role,
        "age_in_candles": age_in_candles,
        "last_touch_index": last_touch_index,
        "candles_since_last_touch": candles_since_last_touch,
        "last_retest_index": last_retest_index,
        "candles_since_last_retest": candles_since_last_retest,
    }


def analyze_support_resistance(
    candles: list[dict[str, Any]],
    tolerance_pct: float = 0.001,
    left_bars: int = 2,
    right_bars: int = 2,
) -> dict[str, Any]:
    """
    Detect support and resistance zones from confirmed swings.

    tolerance_pct:
        Maximum percentage distance between a swing price
        and its current cluster average.

    Example:
        0.001 = 0.1%

    A zone is considered broken after two consecutive
    candle closes beyond its outer boundary.
    """

    if len(candles) < 10:
        raise ValueError(
            "At least 10 candles are required for analysis."
        )

    if (
        isinstance(tolerance_pct, bool)
        or not isinstance(tolerance_pct, (int, float))
        or not 0 < tolerance_pct < 1
    ):
        raise ValueError(
            "Tolerance percentage must be greater than 0 "
            "and less than 1."
        )

    if (
        isinstance(left_bars, bool)
        or not isinstance(left_bars, int)
        or left_bars < 1
    ):
        raise ValueError("left_bars must be a positive integer.")

    if (
        isinstance(right_bars, bool)
        or not isinstance(right_bars, int)
        or right_bars < 1
    ):
        raise ValueError("right_bars must be a positive integer.")

    validate_candle_order(candles)
    validate_candle_data(candles)

    swings = detect_swings(
        candles,
        left_bars=left_bars,
        right_bars=right_bars,
    )

    clusters = _cluster_swings(swings, tolerance_pct)

    zones = []

    for cluster in clusters:
        swing_type = cluster[0]["type"]

        zone_type = (
            "resistance"
            if swing_type == "swing_high"
            else "support"
        )

        prices = [swing["price"] for swing in cluster]

        lowest_price = min(prices)
        highest_price = max(prices)

        midpoint = sum(prices) / len(prices)

        # Add a small buffer around the clustered prices.
        buffer = abs(midpoint) * tolerance_pct / 2

        lower_bound = lowest_price - buffer
        upper_bound = highest_price + buffer

        # The complete zone is only known once all its
        # constituent swings have been confirmed.
        confirmed_at_index = max(
            swing["confirmed_at_index"]
            for swing in cluster
        )

        zone_lifecycle = _calculate_zone_status(
            candles=candles,
            zone_type=zone_type,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            confirmed_at_index=confirmed_at_index,
        )

        zones.append({
            "type": zone_type,
            "lower_bound": round(lower_bound, 8),
            "upper_bound": round(upper_bound, 8),
            "midpoint": round(midpoint, 8),
            "strength": {
                "swing_count": len(cluster),
                "touch_count": zone_lifecycle["touch_count"],
                "successful_retests": zone_lifecycle[
                    "successful_retests"
                ],
            },
            "status": zone_lifecycle["status"],
            "role": zone_lifecycle["role"],
            "broken_at_index": zone_lifecycle["broken_at_index"],
            "retest_count": zone_lifecycle["retest_count"],
            "confirmed_at_index": confirmed_at_index,
            "swing_timestamps": [
                swing["timestamp"] for swing in cluster
            ],
            "age_in_candles": zone_lifecycle["age_in_candles"],
            "last_touch_index": zone_lifecycle["last_touch_index"],
            "candles_since_last_touch": zone_lifecycle[
                "candles_since_last_touch"
            ],
            "last_retest_index": zone_lifecycle["last_retest_index"],
            "candles_since_last_retest": zone_lifecycle[
                "candles_since_last_retest"
            ],
        })

    zones.sort(key=lambda zone: zone["midpoint"])

    support_zones = [
        zone for zone in zones
        if zone["type"] == "support"
    ]

    resistance_zones = [
        zone for zone in zones
        if zone["type"] == "resistance"
    ]

    return {
        "candles_analyzed": len(candles),
        "tolerance_pct": tolerance_pct,
        "total_zones": len(zones),
        "support_zones": support_zones,
        "resistance_zones": resistance_zones,
        "zones": zones,
    }