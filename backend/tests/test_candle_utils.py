from datetime import datetime, timezone

import pytest

from app.data.candle_utils import filter_completed_candles


def make_candles():
    timestamps = [
        "2026-10-30T14:30:00+00:00",
        "2026-10-30T14:45:00+00:00",
        "2026-10-30T15:00:00+00:00",
        "2026-10-30T15:15:00+00:00",
    ]

    return [
        {
            "timestamp": timestamp,
            "open": 1.115,
            "high": 1.116,
            "low": 1.114,
            "close": 1.1155,
        }
        for timestamp in timestamps
    ]


def test_excludes_incomplete_candle():
    candles = make_candles()

    now = datetime(2026, 10, 30, 15, 40, tzinfo=timezone.utc)

    result = filter_completed_candles(
        candles,
        timeframe="M15",
        now=now,
    )

    assert len(result) == 4
    assert result[-1]["timestamp"] == "2026-10-30T15:15:00+00:00"


def test_includes_candle_after_safety_buffer():
    candles = make_candles()

    now = datetime(2026, 10, 30, 15, 46, tzinfo=timezone.utc)

    result = filter_completed_candles(
        candles,
        timeframe="M15",
        now=now,
    )

    assert len(result) == 4


def test_excludes_candle_before_safety_buffer_finishes():
    candles = make_candles()

    now = datetime(2026, 10, 30, 15, 45, 30, tzinfo=timezone.utc)

    result = filter_completed_candles(
        candles,
        timeframe="M15",
        now=now,
    )

    assert len(result) == 4


def test_supports_hourly_timeframe():
    candles = [
        {"timestamp": "2026-10-30T14:00:00+00:00"},
        {"timestamp": "2026-10-30T15:00:00+00:00"},
    ]

    now = datetime(2026, 10, 30, 15, 2, tzinfo=timezone.utc)

    result = filter_completed_candles(
        candles,
        timeframe="H1",
        now=now,
    )

    assert len(result) == 1





@pytest.mark.parametrize("timeframe", ["M5", "1D", "1day"])
def test_rejects_unsupported_timeframe(timeframe):
    with pytest.raises(ValueError):
        filter_completed_candles(
            make_candles(),
            timeframe=timeframe,
        )


def test_rejects_unordered_candles():
    candles = make_candles()
    candles[0], candles[1] = candles[1], candles[0]

    with pytest.raises(ValueError):
        filter_completed_candles(
            candles,
            timeframe="M15",
        )


def test_rejects_timezone_naive_now():
    with pytest.raises(ValueError):
        filter_completed_candles(
            make_candles(),
            timeframe="M15",
            now=datetime(2026, 10, 30, 16, 0),
        )


def test_rejects_timezone_naive_candle_timestamp():
    candles = [
        {"timestamp": "2026-10-30T15:00:00"}
    ]

    with pytest.raises(ValueError):
        filter_completed_candles(
            candles,
            timeframe="M15",
        )


def test_rejects_negative_buffer():
    with pytest.raises(ValueError):
        filter_completed_candles(
            make_candles(),
            timeframe="M15",
            buffer_seconds=-1,
        )
