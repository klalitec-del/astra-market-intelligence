from dataclasses import dataclass
from datetime import datetime
import math
from typing import Any

from app.data.twelve_data import SUPPORTED_SYMBOLS
from app.backtesting.timeframe_sync import get_available_candles


@dataclass(frozen=True)
class ConversionLeg:
    """One step in a currency conversion route."""

    symbol: str
    inverted: bool = False


def _get_supported_currency_pairs() -> list[tuple[str, str, str]]:
    """Extract supported currency pairs from provider symbols."""

    pairs = []

    for symbol in SUPPORTED_SYMBOLS:
        if not isinstance(symbol, str) or "/" not in symbol:
            continue

        parts = symbol.split("/")

        if len(parts) != 2:
            continue

        base, quote = parts

        if len(base) != 3 or len(quote) != 3:
            continue

        pairs.append((base, quote, symbol))

    return sorted(pairs)


def find_conversion_route(
    from_currency: str,
    to_currency: str,
) -> list[ConversionLeg]:
    """
    Find a supported route between two currencies.

    Supports:
        Direct: GBP -> USD using GBP/USD.
        Inverse: USD -> GBP using GBP/USD.
        Cross: EUR -> JPY using EUR/USD and USD/JPY.

    Direct and inverse routes are preferred over cross routes.
    """

    if (
        not isinstance(from_currency, str)
        or not isinstance(to_currency, str)
    ):
        raise ValueError(
            "Currency codes must be strings."
        )

    from_currency = from_currency.strip().upper()
    to_currency = to_currency.strip().upper()

    if (
        len(from_currency) != 3
        or len(to_currency) != 3
        or not from_currency.isalpha()
        or not to_currency.isalpha()
    ):
        raise ValueError(
            "Currencies must be valid three-letter codes."
        )

    if from_currency == to_currency:
        return []

    pairs = _get_supported_currency_pairs()

    # Prefer direct conversion.
    for base, quote, symbol in pairs:
        if base == from_currency and quote == to_currency:
            return [ConversionLeg(symbol)]

    # Next, try inverse conversion.
    for base, quote, symbol in pairs:
        if base == to_currency and quote == from_currency:
            return [ConversionLeg(symbol, inverted=True)]

    # Finally, search for a two-leg cross conversion.
    intermediate_currencies = sorted({
        currency
        for base, quote, _ in pairs
        for currency in (base, quote)
    })

    for intermediate in intermediate_currencies:

        if intermediate in (from_currency, to_currency):
            continue

        first_leg = None
        second_leg = None

        for base, quote, symbol in pairs:
            if base == from_currency and quote == intermediate:
                first_leg = ConversionLeg(symbol)

            elif base == intermediate and quote == from_currency:
                first_leg = ConversionLeg(
                    symbol,
                    inverted=True,
                )

            if base == intermediate and quote == to_currency:
                second_leg = ConversionLeg(symbol)

            elif base == to_currency and quote == intermediate:
                second_leg = ConversionLeg(
                    symbol,
                    inverted=True,
                )

        if first_leg and second_leg:
            return [first_leg, second_leg]

    raise ValueError(
        f"No supported conversion route exists from "
        f"{from_currency} to {to_currency}."
    )


def _validate_conversion_timestamp(
    timestamp: datetime,
) -> datetime:
    """Validate and normalize a conversion decision timestamp."""

    if (
        not isinstance(timestamp, datetime)
        or timestamp.tzinfo is None
        or timestamp.utcoffset() is None
    ):
        raise ValueError(
            "Conversion timestamp must be timezone-aware."
        )

    return timestamp


def _get_latest_available_rate(
    candles: list[dict[str, Any]],
    decision_time: datetime,
    symbol: str,
) -> float:
    """
    Retrieve the latest fully completed 15-minute candle rate.

    A candle is only eligible if its closing time is at or
    before the decision timestamp.
    """

    available_candles = get_available_candles(
        candles=candles,
        timeframe="15M",
        decision_time=decision_time,
    )

    if not available_candles:
        raise ValueError(
            f"No completed conversion candle is available "
            f"for {symbol} at {decision_time.isoformat()}."
        )

    latest_candle = available_candles[-1]

    rate = latest_candle.get("close")

    if (
        isinstance(rate, bool)
        or not isinstance(rate, (int, float))
    ):
        raise ValueError(
            f"Invalid conversion rate for {symbol}."
        )

    rate = float(rate)

    if not math.isfinite(rate) or rate <= 0:
        raise ValueError(
            f"Conversion rate for {symbol} must be "
            "finite and positive."
        )

    return rate


def get_conversion_rate(
    from_currency: str,
    to_currency: str,
    decision_time: datetime,
    conversion_data: dict[str, list[dict[str, Any]]],
) -> float:
    """
    Calculate a historical currency conversion rate.

    The returned rate converts one unit of from_currency
    into to_currency.

    Conversion data must contain the historical candles
    required by the selected route.
    """

    decision_time = _validate_conversion_timestamp(
        decision_time
    )

    if not isinstance(conversion_data, dict):
        raise ValueError(
            "conversion_data must be a dictionary."
        )

    route = find_conversion_route(
        from_currency,
        to_currency,
    )

    # Converting a currency into itself requires no market data.
    if not route:
        return 1.0

    conversion_rate = 1.0

    for leg in route:

        if leg.symbol not in conversion_data:
            raise ValueError(
                f"Missing historical conversion data "
                f"for {leg.symbol}."
            )

        rate = _get_latest_available_rate(
            candles=conversion_data[leg.symbol],
            decision_time=decision_time,
            symbol=leg.symbol,
        )

        if leg.inverted:
            rate = 1.0 / rate

        conversion_rate *= rate

    if (
        not math.isfinite(conversion_rate)
        or conversion_rate <= 0
    ):
        raise ValueError(
            "Calculated conversion rate is invalid."
        )

    return conversion_rate