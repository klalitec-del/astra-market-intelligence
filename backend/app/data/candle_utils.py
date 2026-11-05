from datetime import datetime, timedelta, timezone
from typing import Any



TIMEFRAME_DURATIONS = {
    "M15": timedelta(minutes=15),
    "15M": timedelta(minutes=15),
    "15min": timedelta(minutes=15),

    "H1": timedelta(hours=1),
    "1H": timedelta(hours=1),
    "1h": timedelta(hours=1),

    "H4": timedelta(hours=4),
    "4H": timedelta(hours=4),
    "4h": timedelta(hours=4),
}


def _parse_timestamp(value: Any) -> datetime:
    """Parse an ISO timestamp and require timezone information."""
    if not isinstance(value, str):
        raise ValueError("Candle timestamp must be a string.")

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid candle timestamp: {value}") from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Candle timestamps must include timezone information.")

    return parsed.astimezone(timezone.utc)


def filter_completed_candles(
    candles: list[dict[str, Any]],
    timeframe: str,
    now: datetime | None = None,
    buffer_seconds: int = 60,
) -> list[dict[str, Any]]:
    """
    Return only candles whose expected closing time plus the safety
    buffer has passed.

    Candle timestamps are assumed to represent candle opening times.
    The original candle dictionaries are not modified.
    """
    if not isinstance(candles, list):
        raise ValueError("Candles must be provided as a list.")

    if not isinstance(timeframe, str) or timeframe not in TIMEFRAME_DURATIONS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    if isinstance(buffer_seconds, bool) or not isinstance(buffer_seconds, int):
        raise ValueError("buffer_seconds must be a non-negative integer.")

    if buffer_seconds < 0:
        raise ValueError("buffer_seconds must be a non-negative integer.")

    if now is None:
        now = datetime.now(timezone.utc)

    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime.")

    current_time = now.astimezone(timezone.utc)
    duration = TIMEFRAME_DURATIONS[timeframe]
    safety_buffer = timedelta(seconds=buffer_seconds)

    completed = []
    previous_timestamp = None

    for candle in candles:
        if not isinstance(candle, dict):
            raise ValueError("Each candle must be a dictionary.")

        if "timestamp" not in candle:
            raise ValueError("Every candle must contain a timestamp.")

        candle_open = _parse_timestamp(candle["timestamp"])

        if previous_timestamp is not None and candle_open <= previous_timestamp:
            raise ValueError("Candle timestamps must be strictly increasing.")

        previous_timestamp = candle_open

        expected_finalisation = candle_open + duration + safety_buffer

        if current_time >= expected_finalisation:
            completed.append(candle)

    return completed
