from datetime import datetime, timezone, timedelta

import pytest

from app.backtesting.timeframe_sync import (
    get_candle_close_time,
    get_available_candles,
)


def make_candle(timestamp):
    return {
        "timestamp": timestamp,
        "open": 1.1000,
        "high": 1.1050,
        "low": 1.0950,
        "close": 1.1020,
    }


def test_intraday_candle_close_time():
    candle = make_candle("2026-11-02T09:00:00+00:00")

    result = get_candle_close_time(candle, "15M")

    assert result == datetime(
        2026, 11, 2, 9, 15,
        tzinfo=timezone.utc,
    )


def test_timeframe_alias_is_supported():
    candle = make_candle("2026-11-02T09:00:00+00:00")

    result = get_candle_close_time(candle, "M15")

    assert result.minute == 15


def test_daily_requires_explicit_session_close():
    candle = make_candle("2026-11-02T00:00:00+00:00")

    with pytest.raises(ValueError):
        get_candle_close_time(candle, "1D")


def test_daily_uses_explicit_session_close():
    candle = make_candle("2026-11-02T00:00:00+00:00")

    session_close = datetime(
        2026, 11, 2, 21, 0,
        tzinfo=timezone.utc,
    )

    result = get_candle_close_time(
        candle,
        "1D",
        daily_session_close=session_close,
    )

    assert result == session_close


def test_future_candle_is_excluded():
    candles = [
        make_candle("2026-11-02T09:00:00+00:00"),
        make_candle("2026-11-02T09:15:00+00:00"),
    ]

    decision_time = datetime(
        2026, 11, 2, 9, 20,
        tzinfo=timezone.utc,
    )

    result = get_available_candles(
        candles,
        "15M",
        decision_time,
    )

    assert len(result) == 1
    assert result[0]["timestamp"] == "2026-11-02T09:00:00+00:00"


def test_unfinished_candle_is_excluded():
    candles = [
        make_candle("2026-11-02T09:15:00+00:00"),
    ]

    decision_time = datetime(
        2026, 11, 2, 9, 20,
        tzinfo=timezone.utc,
    )

    result = get_available_candles(
        candles,
        "15M",
        decision_time,
    )

    assert result == []


def test_daily_availability_uses_session_close():
    candle = make_candle("2026-11-02T00:00:00+00:00")

    session_close = datetime(
        2026, 11, 2, 21, 0,
        tzinfo=timezone.utc,
    )

    before_close = datetime(
        2026, 11, 2, 20, 59,
        tzinfo=timezone.utc,
    )

    after_close = datetime(
        2026, 11, 2, 21, 1,
        tzinfo=timezone.utc,
    )

    session_closes = {
        candle["timestamp"]: session_close
    }

    assert get_available_candles(
        [candle],
        "1D",
        before_close,
        session_closes,
    ) == []

    assert len(get_available_candles(
        [candle],
        "1D",
        after_close,
        session_closes,
    )) == 1


def test_daily_close_must_be_after_open():
    candle = make_candle("2026-11-02T00:00:00+00:00")

    invalid_close = datetime(
        2026, 11, 1, 21, 0,
        tzinfo=timezone.utc,
    )

    with pytest.raises(ValueError):
        get_candle_close_time(
            candle,
            "1D",
            daily_session_close=invalid_close,
        )


def test_decision_time_must_be_timezone_aware():
    with pytest.raises(ValueError):
        get_available_candles(
            [],
            "15M",
            datetime(2026, 11, 2, 9, 0),
        )
