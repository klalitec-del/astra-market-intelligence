from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import math
from typing import Any

from fastapi import HTTPException

from app.data.twelve_data import (
    fetch_candles,
    validate_date_range,
    SUPPORTED_SYMBOLS,
)


# Backtesting timeframes and their Twelve Data equivalents.
TIMEFRAME_PROVIDER_NAMES = {
    "15M": "M15",
    "1H": "H1",
    "4H": "H4",
    "1D": "1D",
}

# Calendar durations used to estimate historical warm-up periods.
TIMEFRAME_DURATIONS = {
    "15M": timedelta(minutes=15),
    "1H": timedelta(hours=1),
    "4H": timedelta(hours=4),
    "1D": timedelta(days=1),
}


@dataclass
class HistoricalMarketData:
    """Historical market data prepared for a backtest."""

    symbol: str
    start_date: str
    end_date: str
    timeframe_data: dict[str, list[dict[str, Any]]]

    warmup_candles: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    data_sources: dict[str, str] = field(default_factory=dict)

    conversion_data: dict[str, list[dict[str, Any]]] = field(
        default_factory=dict
    )

    daily_session_closes: dict[str, datetime] = field(default_factory=dict)
    candles_excluded_as_incomplete: dict[str, int] = field(default_factory=dict)

    @property
    def total_candles(self) -> int:
        """Total candles across all primary timeframes."""
        return sum(
            len(candles)
            for candles in self.timeframe_data.values()
        )


def _parse_timestamp(value: Any) -> datetime:
    """Parse a timezone-aware timestamp and convert it to UTC."""

    if not isinstance(value, str):
        raise ValueError(
            "Candle timestamp must be a string."
        )

    try:
        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except ValueError as error:
        raise ValueError(
            f"Invalid candle timestamp: {value}"
        ) from error

    if (
        timestamp.tzinfo is None
        or timestamp.utcoffset() is None
    ):
        raise ValueError(
            "Candle timestamps must include timezone information."
        )

    return timestamp.astimezone(timezone.utc)


def _build_daily_session_closes(
    candles: list[dict[str, Any]],
    exchange_timezone: str,
) -> dict[str, datetime]:
    """Calculate the next local calendar-day boundary for each Daily bar."""

    if not isinstance(exchange_timezone, str) or not exchange_timezone:
        raise ValueError(
            "Daily candles require provider exchange_timezone metadata."
        )

    try:
        local_timezone = ZoneInfo(exchange_timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError(
            f"Invalid provider exchange timezone: {exchange_timezone}"
        ) from error

    session_closes = {}

    for candle in candles:
        timestamp_string = candle["timestamp"]
        candle_open = _parse_timestamp(timestamp_string)
        local_open = candle_open.astimezone(local_timezone)

        next_local_date = local_open.date() + timedelta(days=1)

        local_close = datetime.combine(
            next_local_date,
            local_open.timetz().replace(tzinfo=None),
            tzinfo=local_timezone,
        )

        session_close = local_close.astimezone(timezone.utc)

        if session_close <= candle_open:
            raise ValueError(
                "Calculated Daily bar boundary must be later "
                "than its opening timestamp."
            )

        session_closes[timestamp_string] = session_close

    return session_closes


def _validate_candle(candle: Any) -> datetime:
    """Validate one OHLC candle and return its UTC timestamp."""

    if not isinstance(candle, dict):
        raise ValueError(
            "Every candle must be a dictionary."
        )

    timestamp = _parse_timestamp(
        candle.get("timestamp")
    )

    required_prices = (
        "open",
        "high",
        "low",
        "close",
    )

    prices = {}

    for field_name in required_prices:
        value = candle.get(field_name)

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
        ):
            raise ValueError(
                f"Candle {field_name} must be numeric."
            )

        value = float(value)

        if not math.isfinite(value):
            raise ValueError(
                f"Candle {field_name} must be finite."
            )

        if value <= 0:
            raise ValueError(
                f"Candle {field_name} must be positive."
            )

        prices[field_name] = value

    if prices["high"] < max(
        prices["open"],
        prices["close"],
        prices["low"],
    ):
        raise ValueError(
            "Candle high is inconsistent with OHLC prices."
        )

    if prices["low"] > min(
        prices["open"],
        prices["close"],
        prices["high"],
    ):
        raise ValueError(
            "Candle low is inconsistent with OHLC prices."
        )

    return timestamp


def _validate_candle_series(
    candles: list[dict[str, Any]],
    timeframe: str,
) -> list[dict[str, Any]]:
    """
    Validate and organise one timeframe's candle series.

    Candles must already be strictly chronological.
    The function does not silently sort provider data.
    """

    if not isinstance(candles, list):
        raise ValueError(
            f"{timeframe} candles must be a list."
        )

    if len(candles) < 10:
        raise ValueError(
            f"Insufficient {timeframe} candles. "
            "At least 10 are required."
        )

    previous_timestamp = None

    for candle in candles:
        timestamp = _validate_candle(candle)

        if (
            previous_timestamp is not None
            and timestamp <= previous_timestamp
        ):
            raise ValueError(
                f"{timeframe} candle timestamps must be "
                "strictly increasing without duplicates."
            )

        previous_timestamp = timestamp

    return candles


def _validate_conversion_symbols(
    conversion_symbols: list[str] | None,
) -> list[str]:
    """Validate, normalize and deduplicate conversion symbols."""

    if conversion_symbols is None:
        return []

    if not isinstance(conversion_symbols, list):
        raise ValueError(
            "conversion_symbols must be a list."
        )

    normalized_symbols = []

    for symbol in conversion_symbols:
        if (
            not isinstance(symbol, str)
            or not symbol.strip()
        ):
            raise ValueError(
                "Every conversion symbol must be a non-empty string."
            )

        symbol = symbol.strip().upper()

        if symbol not in SUPPORTED_SYMBOLS:
            raise ValueError(
                f"Unsupported conversion symbol: {symbol}."
            )

        if symbol not in normalized_symbols:
            normalized_symbols.append(symbol)

    return normalized_symbols


def _calculate_warmup_start(
    start_date: str,
    timeframe: str,
    warmup_candle_count: int,
) -> str:
    """
    Estimate an earlier calendar start for indicator warm-up.

    This is a calendar-duration estimate, not an exchange-session
    calculation. Actual returned candles determine the final count.
    """

    duration = TIMEFRAME_DURATIONS[timeframe]

    if len(start_date) == 10:
        requested_start = datetime.combine(
            date.fromisoformat(start_date),
            time.min,
            tzinfo=timezone.utc,
        )
    else:
        requested_start = _parse_timestamp(start_date)

    warmup_start = (
        requested_start
        - duration * warmup_candle_count
    )

    return warmup_start.isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def _load_conversion_data(
    conversion_symbols: list[str],
    start_date: str,
    end_date: str,
    warmup_candle_count: int,
    force_refresh: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """
    Fetch and validate historical 15-minute conversion candles.

    Each conversion symbol is fetched once. The returned candles
    include the requested warm-up period.
    """

    conversion_data = {}

    if not conversion_symbols:
        return conversion_data

    fetch_start = _calculate_warmup_start(
        start_date,
        "15M",
        warmup_candle_count,
    )

    for symbol in conversion_symbols:
        try:
            response = fetch_candles(
                symbol=symbol,
                timeframe="M15",
                start_date=fetch_start,
                end_date=end_date,
                force_refresh=force_refresh,
            )
        except HTTPException:
            raise

        if not isinstance(response, dict):
            raise ValueError(
                f"Invalid provider response for conversion "
                f"symbol {symbol}."
            )

        if response.get("stale"):
            raise ValueError(
                f"Stale historical conversion data received "
                f"for {symbol}. Backtesting requires fresh "
                "historical data."
            )

        candles = response.get("candles")

        conversion_data[symbol] = _validate_candle_series(
            candles,
            f"Conversion {symbol}",
        )

    return conversion_data


def load_historical_market_data(
    symbol: str,
    start_date: str,
    end_date: str,
    warmup_candle_count: int = 100,
    force_refresh: bool = False,
    conversion_symbols: list[str] | None = None,
    market_data_symbol: str | None = None,
    daily_session_closes: dict[str, datetime] | None = None,
) -> HistoricalMarketData:
    """
    Load historical candles for all four backtesting timeframes.

    Timeframes:
        1D, 4H, 1H and 15M.

    Historical warm-up candles are retained before the requested
    backtest start date.

    Optional conversion symbols are loaded using 15-minute candles.
    These are used later to convert instrument profit currency
    into the backtest account currency.

    The loader does not perform trade execution or strategy analysis.

    Args:
        symbol:
            Twelve Data provider symbol, e.g. EUR/USD.

        start_date:
            Requested backtest start date.

        end_date:
            Requested backtest end date.

        warmup_candle_count:
            Number of earlier candles requested for indicator warm-up.

        force_refresh:
            Whether to bypass the provider cache.

        conversion_symbols:
            Additional symbols required for currency conversion.

        market_data_symbol:
            Canonical symbol used by the backtesting engine,
            e.g. EURUSD. Defaults to the provider symbol.

        daily_session_closes:
            Optional explicit mapping from exact Daily candle timestamp
            strings to timezone-aware completion boundaries. When omitted,
            boundaries are derived from Twelve Data's Daily candle
            timestamps and exchange timezone.
    """

    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError(
            "A valid trading symbol is required."
        )

    # Normalize the Twelve Data provider symbol.
    symbol = symbol.strip().upper()

    # Normalize the canonical backtesting symbol.
    if market_data_symbol is not None:
        if (
            not isinstance(market_data_symbol, str)
            or not market_data_symbol.strip()
        ):
            raise ValueError(
                "market_data_symbol must be a non-empty string."
            )

        market_data_symbol = market_data_symbol.strip().upper()
    else:
        market_data_symbol = symbol

    if (
        not isinstance(warmup_candle_count, int)
        or isinstance(warmup_candle_count, bool)
        or warmup_candle_count < 0
    ):
        raise ValueError(
            "warmup_candle_count must be a non-negative integer."
        )

    try:
        normalized_start, normalized_end = validate_date_range(
            start_date,
            end_date,
        )
    except ValueError as error:
        raise ValueError(
            f"Invalid backtest date range: {error}"
        ) from error

    conversion_symbols = _validate_conversion_symbols(
        conversion_symbols
    )

    daily_session_closes_provided = daily_session_closes is not None

    if daily_session_closes is None:
        daily_session_closes = {}
    elif not isinstance(daily_session_closes, dict):
        raise ValueError(
            "daily_session_closes must be a dictionary."
        )
    else:
        daily_session_closes = dict(daily_session_closes)

    for candle_timestamp, session_close in daily_session_closes.items():
        if (
            not isinstance(candle_timestamp, str)
            or not candle_timestamp.strip()
        ):
            raise ValueError(
                "Daily session-close mapping keys must be "
                "non-empty timestamp strings."
            )

        if (
            not isinstance(session_close, datetime)
            or session_close.tzinfo is None
            or session_close.utcoffset() is None
        ):
            raise ValueError(
                "Every Daily session close must be a "
                "timezone-aware datetime."
            )

    timeframe_data = {}
    warmup_counts = {}
    data_sources = {}
    candles_excluded_as_incomplete = {}
    warnings = []

    if len(normalized_start) == 10:
        comparison_start = datetime.combine(
            date.fromisoformat(normalized_start),
            time.min,
            tzinfo=timezone.utc,
        )
    else:
        comparison_start = _parse_timestamp(
            normalized_start
        )

    for timeframe, provider_timeframe in (
        TIMEFRAME_PROVIDER_NAMES.items()
    ):
        fetch_start = _calculate_warmup_start(
            normalized_start,
            timeframe,
            warmup_candle_count,
        )

        try:
            response = fetch_candles(
                symbol=symbol,
                timeframe=provider_timeframe,
                start_date=fetch_start,
                end_date=normalized_end,
                force_refresh=force_refresh,
            )
        except HTTPException:
            raise

        if not isinstance(response, dict):
            raise ValueError(
                f"Invalid provider response for {timeframe}."
            )

        if response.get("stale"):
            raise ValueError(
                f"Stale historical data received for {timeframe}. "
                "Backtesting requires fresh historical data."
            )

        candles = response.get("candles")

        validated_candles = _validate_candle_series(
            candles,
            timeframe,
        )

        if timeframe == "1D" and not daily_session_closes_provided:
            exchange_timezone = response.get("exchange_timezone")

            daily_session_closes = _build_daily_session_closes(
                candles=validated_candles,
                exchange_timezone=exchange_timezone,
            )

        excluded_count = response.get(
            "candles_excluded_as_incomplete",
            0,
        )

        if (
            isinstance(excluded_count, bool)
            or not isinstance(excluded_count, int)
            or excluded_count < 0
        ):
            raise ValueError(
                f"Invalid incomplete candle count for {timeframe}."
            )

        candles_excluded_as_incomplete[timeframe] = excluded_count

        timeframe_data[timeframe] = validated_candles

        warmup_counts[timeframe] = sum(
            _parse_timestamp(candle["timestamp"])
            < comparison_start
            for candle in validated_candles
        )

        data_sources[timeframe] = response.get(
            "data_source",
            "UNKNOWN",
        )

        warning = response.get("warning")

        if warning and warning not in warnings:
            warnings.append(warning)

        if warmup_counts[timeframe] < warmup_candle_count:
            warnings.append(
                f"{timeframe}: Only "
                f"{warmup_counts[timeframe]} warm-up candles "
                f"were returned; "
                f"{warmup_candle_count} were requested."
            )

    conversion_data = _load_conversion_data(
        conversion_symbols=conversion_symbols,
        start_date=normalized_start,
        end_date=normalized_end,
        warmup_candle_count=warmup_candle_count,
        force_refresh=force_refresh,
    )

    if not daily_session_closes_provided:
        warnings.append(
            "Daily bar completion boundaries are derived from "
            "Twelve Data candle timestamps and exchange timezone. "
            "They represent provider calendar-day boundaries, "
            "not verified broker trading-session closes."
        )

    return HistoricalMarketData(
        symbol=market_data_symbol,
        start_date=normalized_start,
        end_date=normalized_end,
        timeframe_data=timeframe_data,
        warmup_candles=warmup_counts,
        warnings=warnings,
        data_sources=data_sources,
        conversion_data=conversion_data,
        daily_session_closes=daily_session_closes,
        candles_excluded_as_incomplete=candles_excluded_as_incomplete,
    )