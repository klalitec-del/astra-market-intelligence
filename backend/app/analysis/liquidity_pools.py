from numbers import Real
import math
from typing import Any


def detect_equal_liquidity_pools(
    candles: list[dict[str, Any]],
    swings: list[dict[str, Any]],
    tolerance_pct: float = 0.0005,
) -> dict[str, list[dict[str, Any]]]:
    """
    Detect equal-high and equal-low liquidity pools.

    A pool requires at least two confirmed swings whose prices
    fall within the configured percentage tolerance.

    Pools become usable only after every contributing swing
    has been confirmed. Lifecycle checks begin on the next candle.
    """

    if (
        isinstance(tolerance_pct, bool)
        or not isinstance(tolerance_pct, Real)
        or not math.isfinite(tolerance_pct)
        or tolerance_pct <= 0
    ):
        raise ValueError(
            "tolerance_pct must be a positive finite number."
        )

    if not isinstance(candles, list):
        raise ValueError("Candles must be provided as a list.")

    if not isinstance(swings, list):
        raise ValueError("Swings must be provided as a list.")

    pools = {
        "equal_highs": [],
        "equal_lows": [],
    }

    swing_types = {
        "swing_high": "equal_highs",
        "swing_low": "equal_lows",
    }

    grouped_swings = {
        "swing_high": [],
        "swing_low": [],
    }

    for swing in swings:
        swing_type = swing.get("type")

        if swing_type not in swing_types:
            raise ValueError("Swing type must be swing_high or swing_low.")

        price = swing.get("price")
        index = swing.get("index")
        confirmed_at = swing.get("confirmed_at_index")

        if (
            isinstance(price, bool)
            or not isinstance(price, Real)
            or not math.isfinite(price)
            or price <= 0
        ):
            raise ValueError("Swing prices must be positive finite numbers.")

        if (
            isinstance(index, bool)
            or not isinstance(index, int)
            or index < 0
        ):
            raise ValueError("Swing indices must be non-negative integers.")

        if (
            isinstance(confirmed_at, bool)
            or not isinstance(confirmed_at, int)
            or confirmed_at < index
        ):
            raise ValueError(
                "Swing confirmation indices must be valid "
                "and cannot precede the swing."
            )

        if index >= len(candles) or confirmed_at >= len(candles):
            raise ValueError(
                "Swing indices must refer to candles in the supplied data."
            )

        grouped_swings[swing_type].append(swing)

    for swing_type, pool_type in swing_types.items():
        ordered = sorted(
            grouped_swings[swing_type],
            key=lambda swing: swing["price"],
        )

        clusters = []
        current_cluster = []

        for swing in ordered:
            proposed = current_cluster + [swing]

            prices = [item["price"] for item in proposed]
            midpoint = sum(prices) / len(prices)

            within_tolerance = (
                max(prices) - min(prices)
            ) / midpoint <= tolerance_pct

            if not current_cluster or within_tolerance:
                current_cluster.append(swing)
            else:
                if len(current_cluster) >= 2:
                    clusters.append(current_cluster)

                current_cluster = [swing]

        if len(current_cluster) >= 2:
            clusters.append(current_cluster)

        for cluster in clusters:
            prices = [swing["price"] for swing in cluster]
            lower_bound = min(prices)
            upper_bound = max(prices)
            confirmed_at_index = max(
                swing["confirmed_at_index"]
                for swing in cluster
            )

            pool = {
                "type": pool_type,
                "price": sum(prices) / len(prices),
                "lower_bound": lower_bound,
                "upper_bound": upper_bound,
                "swing_count": len(cluster),
                "swings": [
                    {
                        "index": swing["index"],
                        "timestamp": swing["timestamp"],
                        "price": swing["price"],
                        "confirmed_at_index": (
                            swing["confirmed_at_index"]
                        ),
                    }
                    for swing in sorted(
                        cluster,
                        key=lambda item: item["index"],
                    )
                ],
                "confirmed_at_index": confirmed_at_index,
                "status": "active",
                "swept_at_index": None,
                "sweep_events": [],
                "broken_at_index": None,
            }

            for index in range(confirmed_at_index + 1, len(candles)):
                candle = candles[index]

                if pool_type == "equal_highs":
                    if candle["close"] > upper_bound:
                        pool["status"] = "broken"
                        pool["broken_at_index"] = index
                        break

                    is_sweep = (
                        candle["high"] > upper_bound
                        and candle["close"] <= upper_bound
                    )

                else:
                    if candle["close"] < lower_bound:
                        pool["status"] = "broken"
                        pool["broken_at_index"] = index
                        break

                    is_sweep = (
                        candle["low"] < lower_bound
                        and candle["close"] >= lower_bound
                    )

                if is_sweep:
                    if pool["swept_at_index"] is None:
                        pool["swept_at_index"] = index

                    pool["status"] = "swept"

                    pool["sweep_events"].append({
                        "index": index,
                        "timestamp": candle["timestamp"],
                        "price": (
                            candle["high"]
                            if pool_type == "equal_highs"
                            else candle["low"]
                        ),
                        "close": candle["close"],
                    })

            pools[pool_type].append(pool)

    return pools
