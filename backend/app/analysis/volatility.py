import math
from numbers import Real
from typing import Any


def _validate_candles(
    candles: list[dict[str, Any]],
) -> None:
    """Validate candle structure, OHLC prices, and chronological order."""

    if not isinstance(candles, list):
        raise ValueError("Candles must be provided as a list.")

    previous_timestamp = None

    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError(f"Candle {index} must be a dictionary.")

        if "timestamp" not in candle:
            raise ValueError(f"Candle {index} is missing its timestamp.")

        timestamp = candle["timestamp"]

        if timestamp is None:
            raise ValueError(
                f"Candle {index} has an invalid timestamp."
            )

        if previous_timestamp is not None:
            try:
                if timestamp <= previous_timestamp:
                    raise ValueError(
                        "Candles must be in strictly chronological order."
                    )
            except TypeError as error:
                raise ValueError(
                    "Candle timestamps must use compatible types."
                ) from error

        previous_timestamp = timestamp

        prices = {}

        for field in ("open", "high", "low", "close"):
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


def calculate_atr(
    candles: list[dict[str, Any]],
    period: int = 14,
) -> list[float | None]:
    """Calculate Average True Range using Wilder's smoothing."""

    if (
        isinstance(period, bool)
        or not isinstance(period, int)
        or period < 1
    ):
        raise ValueError("period must be a positive integer.")

    _validate_candles(candles)

    if not candles:
        return []

    result: list[float | None] = [None] * len(candles)
    true_ranges = []

    for index, candle in enumerate(candles):
        high = float(candle["high"])
        low = float(candle["low"])

        if index == 0:
            true_range = high - low
        else:
            previous_close = float(candles[index - 1]["close"])

            true_range = max(
                high - low,
                abs(high - previous_close),
                abs(low - previous_close),
            )

        true_ranges.append(true_range)

        if index == period - 1:
            result[index] = sum(true_ranges) / period

        elif index >= period:
            previous_atr = result[index - 1]

            if previous_atr is None:
                raise RuntimeError("ATR calculation state is invalid.")

            result[index] = (
                (previous_atr * (period - 1)) + true_range
            ) / period

    return result


def _build_atr_percentage(
    candles: list[dict[str, Any]],
    atr_values: list[float | None],
) -> list[float | None]:
    """Convert ATR values into percentages of each candle's close."""

    result: list[float | None] = []

    for candle, atr in zip(candles, atr_values):
        close = float(candle["close"])

        if atr is None or close <= 0:
            result.append(None)
        else:
            result.append((atr / close) * 100)

    return result


def calculate_atr_percentage(
    candles: list[dict[str, Any]],
    period: int = 14,
) -> list[float | None]:
    """Calculate ATR as a percentage of closing price."""

    atr_values = calculate_atr(candles, period=period)
    return _build_atr_percentage(candles, atr_values)


def calculate_volatility_percentile(
    atr_percentages: list[float | None],
    lookback: int = 100,
) -> list[float | None]:
    """
    Rank each ATR percentage against preceding valid observations.

    The current observation is excluded from its comparison window.
    """

    if (
        isinstance(lookback, bool)
        or not isinstance(lookback, int)
        or lookback < 1
    ):
        raise ValueError("lookback must be a positive integer.")

    if not isinstance(atr_percentages, list):
        raise ValueError("ATR percentages must be provided as a list.")

    for index, value in enumerate(atr_percentages):
        if value is None:
            continue

        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(
                f"ATR percentage at index {index} must be a finite, "
                "non-negative number or None."
            )

    result: list[float | None] = [None] * len(atr_percentages)
    historical_values: list[float] = []

    for index, current_value in enumerate(atr_percentages):
        if current_value is not None and len(historical_values) >= lookback:
            comparison_values = historical_values[-lookback:]

            values_below = sum(
                value < current_value
                for value in comparison_values
            )
            values_equal = sum(
                value == current_value
                for value in comparison_values
            )

            result[index] = (
                (values_below + (0.5 * values_equal))
                / lookback
            ) * 100

        if current_value is not None:
            historical_values.append(float(current_value))

    return result


def _classify_volatility(percentile: float | None) -> str:
    """Classify volatility using its historical percentile rank."""

    if percentile is None:
        return "insufficient_data"

    if percentile < 25:
        return "low"

    if percentile > 75:
        return "high"

    return "normal"


def analyze_volatility(
    candles: list[dict[str, Any]],
    atr_period: int = 14,
    lookback: int = 100,
) -> dict[str, Any]:
    """Analyse ATR, relative ATR, and historical volatility."""

    atr_values = calculate_atr(candles, period=atr_period)

    atr_percentages = _build_atr_percentage(
        candles,
        atr_values,
    )

    percentiles = calculate_volatility_percentile(
        atr_percentages,
        lookback=lookback,
    )

    classifications = [
        _classify_volatility(percentile)
        for percentile in percentiles
    ]

    current = {
        "atr": atr_values[-1] if atr_values else None,
        "atr_percentage": (
            atr_percentages[-1] if atr_percentages else None
        ),
        "volatility_percentile": (
            percentiles[-1] if percentiles else None
        ),
        "classification": (
            classifications[-1]
            if classifications
            else "insufficient_data"
        ),
    }

    return {
        "atr_period": atr_period,
        "lookback": lookback,
        "candles_analyzed": len(candles),
        "atr_values": atr_values,
        "atr_percentage_values": atr_percentages,
        "volatility_percentiles": percentiles,
        "classifications": classifications,
        "current": current,
    }
