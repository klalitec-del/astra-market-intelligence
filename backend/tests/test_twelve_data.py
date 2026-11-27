import json
from datetime import date, datetime, timezone

import pytest
from fastapi import HTTPException

from app.data import twelve_data


@pytest.fixture(autouse=True)
def reset_market_cache(monkeypatch):
    """Give every test an independent cache."""
    monkeypatch.setattr(twelve_data, "_market_data_cache", {})


def fake_candles(symbol="EUR/USD", timeframe="M15", count=120):
    """Generate predictable fake provider data."""
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "data_source": "TWELVE_DATA",
        "warning": "Test data only.",
        "candles": [
            {
                "timestamp": f"2026-01-01T00:{i:02d}:00+00:00",
                "open": 1.1000,
                "high": 1.1050,
                "low": 1.0950,
                "close": 1.1020,
                "volume": 100,
            }
            for i in range(count)
        ],
    }


def test_first_request_fetches_fresh_data(monkeypatch):
    calls = []

    def fake_provider(symbol, timeframe, count):
        calls.append((symbol, timeframe, count))
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    result = twelve_data.fetch_candles("EUR/USD", "M15", 10)

    assert len(calls) == 1
    assert result["data_source"] == "TWELVE_DATA"
    assert result["cache_hit"] is False
    assert result["stale"] is False
    assert len(result["candles"]) == 10


def test_repeated_request_uses_cache(monkeypatch):
    calls = []

    def fake_provider(symbol, timeframe, count):
        calls.append(symbol)
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    first = twelve_data.fetch_candles("EUR/USD", "M15", 10)
    second = twelve_data.fetch_candles("EUR/USD", "M15", 10)

    assert len(calls) == 1
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True
    assert second["data_source"] == "TWELVE_DATA_CACHE"


def test_expired_cache_triggers_fresh_request(monkeypatch):
    calls = []
    clock = [100.0]

    monkeypatch.setattr(
        twelve_data.time,
        "monotonic",
        lambda: clock[0],
    )

    def fake_provider(symbol, timeframe, count):
        calls.append(symbol)
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    first = twelve_data.fetch_candles("EUR/USD", "M15", 10)

    # M15 cache expires after 60 seconds.
    clock[0] += 61

    second = twelve_data.fetch_candles("EUR/USD", "M15", 10)

    assert len(calls) == 2
    assert first["cache_hit"] is False
    assert second["cache_hit"] is False
    assert second["stale"] is False


def test_manual_refresh_bypasses_cache(monkeypatch):
    calls = []

    def fake_provider(symbol, timeframe, count):
        calls.append(symbol)
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    twelve_data.fetch_candles("EUR/USD", "M15", 10)

    refreshed = twelve_data.fetch_candles(
        "EUR/USD",
        "M15",
        10,
        force_refresh=True,
    )

    assert len(calls) == 2
    assert refreshed["cache_hit"] is False
    assert refreshed["stale"] is False


def test_stale_cache_is_returned_when_provider_fails(monkeypatch):
    clock = [100.0]

    monkeypatch.setattr(
        twelve_data.time,
        "monotonic",
        lambda: clock[0],
    )

    def fake_provider(symbol, timeframe, count):
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    original = twelve_data.fetch_candles("EUR/USD", "M15", 10)

    # Expire the cache.
    clock[0] += 61

    def failing_provider(symbol, timeframe, count):
        raise HTTPException(
            status_code=503,
            detail="Provider temporarily unavailable.",
        )

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        failing_provider,
    )

    result = twelve_data.fetch_candles("EUR/USD", "M15", 10)

    assert result["candles"] == original["candles"]
    assert result["data_source"] == "TWELVE_DATA_CACHE_STALE"
    assert result["cache_hit"] is True
    assert result["stale"] is True
    assert "Expired cached candles" in result["warning"]


def test_cache_isolated_by_symbol(monkeypatch):
    calls = []

    def fake_provider(symbol, timeframe, count):
        calls.append(symbol)
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    eur = twelve_data.fetch_candles("EUR/USD", "M15", 10)
    gbp = twelve_data.fetch_candles("GBP/USD", "M15", 10)

    assert len(calls) == 2
    assert eur["symbol"] == "EUR/USD"
    assert gbp["symbol"] == "GBP/USD"


def test_cache_isolated_by_timeframe(monkeypatch):
    calls = []

    def fake_provider(symbol, timeframe, count):
        calls.append(timeframe)
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    m15 = twelve_data.fetch_candles("EUR/USD", "M15", 10)
    h1 = twelve_data.fetch_candles("EUR/USD", "H1", 10)

    assert len(calls) == 2
    assert m15["timeframe"] == "M15"
    assert h1["timeframe"] == "H1"


def test_cache_isolated_by_candle_count(monkeypatch):
    calls = []

    def fake_provider(symbol, timeframe, count):
        calls.append(count)
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    small = twelve_data.fetch_candles("EUR/USD", "M15", 10)
    large = twelve_data.fetch_candles("EUR/USD", "M15", 20)

    assert len(calls) == 2
    assert len(small["candles"]) == 10
    assert len(large["candles"]) == 20


def test_cache_returns_independent_data_copies(monkeypatch):
    def fake_provider(symbol, timeframe, count):
        return fake_candles(symbol, timeframe, count)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    first = twelve_data.fetch_candles("EUR/USD", "M15", 10)

    first["candles"][0]["close"] = 999

    second = twelve_data.fetch_candles("EUR/USD", "M15", 10)

    assert second["candles"][0]["close"] == 1.1020


# ==========================================
# HISTORICAL DATA TESTS
# ==========================================


def test_validate_date_range_accepts_valid_dates():
    start, end = twelve_data.validate_date_range(
        "2026-01-01",
        "2026-01-31",
    )

    assert start == "2026-01-01"
    assert end == "2026-01-31"


def test_validate_date_range_accepts_timezone_aware_datetimes():
    start, end = twelve_data.validate_date_range(
        "2026-01-01T00:00:00+01:00",
        "2026-01-31T23:59:59+01:00",
    )

    assert start == "2025-12-31T23:00:00Z"
    assert end == "2026-01-31T22:59:59Z"


def test_validate_date_range_rejects_invalid_dates():
    with pytest.raises(ValueError):
        twelve_data.validate_date_range(
            "invalid-date",
            "2026-01-31",
        )


def test_validate_date_range_rejects_reversed_dates():
    with pytest.raises(ValueError):
        twelve_data.validate_date_range(
            "2026-02-01",
            "2026-01-01",
        )


def test_validate_date_range_rejects_timezone_naive_datetimes():
    with pytest.raises(ValueError):
        twelve_data.validate_date_range(
            "2026-01-01T10:00:00",
            "2026-01-31T10:00:00",
        )


def test_historical_request_requires_both_dates():
    with pytest.raises(HTTPException) as error:
        twelve_data.fetch_candles(
            symbol="EUR/USD",
            timeframe="M15",
            start_date="2026-01-01",
        )

    assert error.value.status_code == 422


def test_historical_request_passes_date_range_to_provider(monkeypatch):
    calls = []

    def fake_provider(
        symbol,
        timeframe,
        count=120,
        start_date=None,
        end_date=None,
    ):
        calls.append({
            "symbol": symbol,
            "timeframe": timeframe,
            "start_date": start_date,
            "end_date": end_date,
        })

        return fake_candles(symbol, timeframe, 10)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    result = twelve_data.fetch_candles(
        symbol="EUR/USD",
        timeframe="M15",
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    assert len(calls) == 1
    assert calls[0]["start_date"] == "2026-01-01"
    assert calls[0]["end_date"] == "2026-01-31"
    assert result["cache_hit"] is False


def test_different_historical_ranges_use_separate_cache_entries(
    monkeypatch,
):
    calls = []

    def fake_provider(
        symbol,
        timeframe,
        count=120,
        start_date=None,
        end_date=None,
    ):
        calls.append((start_date, end_date))
        return fake_candles(symbol, timeframe, 10)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    first = twelve_data.fetch_candles(
        symbol="EUR/USD",
        timeframe="M15",
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    second = twelve_data.fetch_candles(
        symbol="EUR/USD",
        timeframe="M15",
        start_date="2026-02-01",
        end_date="2026-02-28",
    )

    assert len(calls) == 2
    assert first["cache_hit"] is False
    assert second["cache_hit"] is False


def test_repeated_historical_request_uses_cache(monkeypatch):
    calls = []

    def fake_provider(
        symbol,
        timeframe,
        count=120,
        start_date=None,
        end_date=None,
    ):
        calls.append(start_date)
        return fake_candles(symbol, timeframe, 10)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    first = twelve_data.fetch_candles(
        symbol="EUR/USD",
        timeframe="M15",
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    second = twelve_data.fetch_candles(
        symbol="EUR/USD",
        timeframe="M15",
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    assert len(calls) == 1
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True


def test_historical_request_does_not_use_stale_cache_fallback(
    monkeypatch,
):
    clock = [100.0]

    monkeypatch.setattr(
        twelve_data.time,
        "monotonic",
        lambda: clock[0],
    )

    def fake_provider(
        symbol,
        timeframe,
        count=120,
        start_date=None,
        end_date=None,
    ):
        return fake_candles(symbol, timeframe, 10)

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        fake_provider,
    )

    twelve_data.fetch_candles(
        symbol="EUR/USD",
        timeframe="M15",
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    # Expire the historical cache.
    clock[0] += 3601

    def failing_provider(
        symbol,
        timeframe,
        count=120,
        start_date=None,
        end_date=None,
    ):
        raise HTTPException(
            status_code=503,
            detail="Provider unavailable.",
        )

    monkeypatch.setattr(
        twelve_data,
        "_fetch_candles_from_provider",
        failing_provider,
    )

    with pytest.raises(HTTPException) as error:
        twelve_data.fetch_candles(
            symbol="EUR/USD",
            timeframe="M15",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )

    assert error.value.status_code == 503


class FakeProviderResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def make_daily_provider_payload(count=10, exchange_timezone="America/New_York"):
    from datetime import timedelta

    start = date(2026, 3, 1)
    values = []

    for index in range(count):
        candle_date = start + timedelta(days=index)
        values.append({
            "datetime": candle_date.isoformat(),
            "open": "1.1000",
            "high": "1.1050",
            "low": "1.0950",
            "close": "1.1020",
        })

    return {
        "meta": {
            "symbol": "EUR/USD",
            "exchange_timezone": exchange_timezone,
        },
        "values": list(reversed(values)),
    }


def mock_provider_response(monkeypatch, payload):
    monkeypatch.setenv("TWELVE_DATA_API_KEY", "test-api-key")
    monkeypatch.setattr(
        twelve_data,
        "urlopen",
        lambda request, timeout: FakeProviderResponse(payload),
    )


def test_historical_daily_candles_keep_newest_and_use_exchange_timezone(
    monkeypatch,
):
    payload = make_daily_provider_payload(count=10)
    mock_provider_response(monkeypatch, payload)

    result = twelve_data._fetch_candles_from_provider(
        symbol="EUR/USD",
        timeframe="1D",
        start_date="2026-03-01",
        end_date="2026-03-10",
        now=datetime(2026, 3, 12, tzinfo=timezone.utc),
    )

    assert len(result["candles"]) == 10
    assert result["candles_excluded_as_incomplete"] == 0
    assert result["candles"][-1]["timestamp"] == "2026-03-10T04:00:00+00:00"
    assert result["candles"][0]["timestamp"] == "2026-03-01T05:00:00+00:00"


def test_live_daily_candles_exclude_newest_candle(monkeypatch):
    payload = make_daily_provider_payload(count=11)
    mock_provider_response(monkeypatch, payload)

    result = twelve_data._fetch_candles_from_provider(
        symbol="EUR/USD",
        timeframe="1D",
        count=30,
        now=datetime(2026, 3, 12, tzinfo=timezone.utc),
    )

    assert len(result["candles"]) == 10
    assert result["candles_excluded_as_incomplete"] == 1
    assert result["candles"][-1]["timestamp"] == "2026-03-10T04:00:00+00:00"


@pytest.mark.parametrize(
    "exchange_timezone",
    [None, "Invalid/Timezone"],
)
def test_daily_candles_reject_missing_or_invalid_exchange_timezone(
    monkeypatch,
    exchange_timezone,
):
    payload = make_daily_provider_payload(
        count=10,
        exchange_timezone=exchange_timezone,
    )
    mock_provider_response(monkeypatch, payload)

    with pytest.raises(HTTPException) as error:
        twelve_data._fetch_candles_from_provider(
            symbol="EUR/USD",
            timeframe="1D",
            start_date="2026-03-01",
            end_date="2026-03-10",
        )

    assert error.value.status_code == 502
    assert error.value.detail == "Twelve Data returned malformed candle data."


def test_historical_daily_request_excludes_current_exchange_date(monkeypatch):
    payload = make_daily_provider_payload(count=11)
    mock_provider_response(monkeypatch, payload)

    result = twelve_data._fetch_candles_from_provider(
        symbol="EUR/USD",
        timeframe="1D",
        start_date="2026-03-01",
        end_date="2026-03-11",
        now=datetime(2026, 3, 11, 12, tzinfo=timezone.utc),
    )

    assert len(result["candles"]) == 10
    assert result["candles_excluded_as_incomplete"] == 1
    assert result["candles"][-1]["timestamp"] == "2026-03-10T04:00:00+00:00"
