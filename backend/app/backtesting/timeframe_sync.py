from datetime import datetime, timedelta, timezone
from typing import Any


TIMEFRAME_DURATIONS = {
    "15M": timedelta(minutes=15),
    "1H": timedelta(hours=1),
    "4H": timedelta(hours=4),
}


TIMEFRAME_ALIASES = {
    "M15": "15M",
    "15M": "15M",
    "H1": "1H",
    "1H": "1H",
    "H4": "4H",
    "4H": "4H",
}


def _parse_timestamp(value: Any) -> datetime:
    """Parse a timezone-aware timestamp and convert it to UTC."""

    if not isinstance(value, str):
        raise ValueError("Candle timestamp must be a string.")

    try:
        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except ValueError as error:
        raise ValueError(
            f"Invalid candle timestamp: {value}"
        ) from error

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError(
            "Candle timestamps must include timezone information."
        )

    return timestamp.astimezone(timezone.utc)


def get_candle_close_time(
    candle: dict[str, Any],
    timeframe: str,
    daily_session_close: datetime | None = None,
) -> datetime:
    """
    Calculate when a candle becomes available for analysis.

    Intraday timestamps represent candle opening times.

    Daily candles require an explicit session-close time.
    """

    if not isinstance(candle, dict):
        raise ValueError("Candle must be a dictionary.")

    if "timestamp" not in candle:
        raise ValueError("Candle must contain a timestamp.")

    timestamp = _parse_timestamp(candle["timestamp"])

    normalized_timeframe = TIMEFRAME_ALIASES.get(
        timeframe,
        timeframe,
    )

    if normalized_timeframe in TIMEFRAME_DURATIONS:
        return (
            timestamp
            + TIMEFRAME_DURATIONS[normalized_timeframe]
        )

    if normalized_timeframe == "1D":
        if daily_session_close is None:
            raise ValueError(
                "Daily candles require an explicit session-close time."
            )

        if (
            daily_session_close.tzinfo is None
            or daily_session_close.utcoffset() is None
        ):
            raise ValueError(
                "Daily session-close time must be timezone-aware."
            )

        close_time = daily_session_close.astimezone(timezone.utc)

        if close_time <= timestamp:
            raise ValueError(
                "Daily session-close time must be after candle timestamp."
            )

        return close_time

    raise ValueError(
        f"Unsupported timeframe: {timeframe}"
    )


def get_available_candles(
    candles: list[dict[str, Any]],
    timeframe: str,
    decision_time: datetime,
    daily_session_closes: dict[str, datetime] | None = None,
) -> list[dict[str, Any]]:
    """
    Return only candles completed by decision_time.

    The returned candle dictionaries are not modified.
    """

    if not isinstance(candles, list):
        raise ValueError("Candles must be provided as a list.")

    if (
        not isinstance(decision_time, datetime)
        or decision_time.tzinfo is None
        or decision_time.utcoffset() is None
    ):
        raise ValueError(
            "decision_time must be timezone-aware."
        )

    decision_time = decision_time.astimezone(timezone.utc)

    available = []
    previous_timestamp = None

    for candle in candles:

        timestamp = _parse_timestamp(
            candle.get("timestamp")
        )

        if (
            previous_timestamp is not None
            and timestamp <= previous_timestamp
        ):
            raise ValueError(
                "Candle timestamps must be strictly increasing."
            )

        previous_timestamp = timestamp

        daily_close = None

        normalized_timeframe = TIMEFRAME_ALIASES.get(
            timeframe,
            timeframe,
        )

        if normalized_timeframe == "1D":
            if daily_session_closes is None:
                raise ValueError(
                    "Daily session-close information is required."
                )

            daily_close = daily_session_closes.get(
                candle["timestamp"]
            )

            if daily_close is None:
                raise ValueError(
                    "Missing Daily session-close information."
                )

        close_time = get_candle_close_time(
            candle,
            timeframe,
            daily_session_close=daily_close,
        )

        if close_time <= decision_time:
            available.append(candle)

    return available
