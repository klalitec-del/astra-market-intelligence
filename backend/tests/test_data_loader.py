import pytest
from fastapi import HTTPException

from app.backtesting import data_loader


def make_candles(count=120, start_hour=0):
    """Generate chronological test candles."""

    from datetime import datetime, timedelta, timezone

    start = datetime(
        2026, 1, 1, start_hour, 0,
        tzinfo=timezone.utc,
    )

    candles = []

    for i in range(count):
        timestamp = start + timedelta(minutes=15 * i)

        candles.append({
            "timestamp": timestamp.isoformat(),
            "open": 1.1000,
            "high": 1.1050,
            "low": 1.0950,
            "close": 1.1020,
            "volume": 100,
        })

    return candles


def fake_response(timeframe, candles=None):
    return {
        "symbol": "EUR/USD",
        "timeframe": timeframe,
        "data_source": "TWELVE_DATA",
        "exchange_timezone": "America/New_York",
        "warning": "Test data only.",
        "stale": False,
        "candles": candles or make_candles(),
    }


def test_loader_requests_all_four_timeframes(monkeypatch):
    calls = []

    def fake_fetch_candles(**kwargs):
        calls.append(kwargs)

        return fake_response(
            kwargs["timeframe"]
        )

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    result = data_loader.load_historical_market_data(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    assert len(calls) == 4

    assert {
        call["timeframe"]
        for call in calls
    } == {"1D", "H4", "H1", "M15"}

    assert set(result.timeframe_data) == {
        "1D", "4H", "1H", "15M"
    }


def test_loader_passes_requested_end_date(monkeypatch):
    calls = []

    def fake_fetch_candles(**kwargs):
        calls.append(kwargs)
        return fake_response(kwargs["timeframe"])

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    data_loader.load_historical_market_data(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-03-31",
    )

    assert all(
        call["end_date"] == "2026-03-31"
        for call in calls
    )


def test_loader_requests_warmup_history(monkeypatch):
    calls = []

    def fake_fetch_candles(**kwargs):
        calls.append(kwargs)
        return fake_response(kwargs["timeframe"])

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    data_loader.load_historical_market_data(
        symbol="EUR/USD",
        start_date="2026-01-10",
        end_date="2026-01-31",
        warmup_candle_count=20,
    )

    for call in calls:
        assert call["start_date"] < "2026-01-10"


def test_loader_rejects_invalid_symbol(monkeypatch):
    with pytest.raises(ValueError):
        data_loader.load_historical_market_data(
            symbol="",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )


def test_loader_rejects_invalid_date_range(monkeypatch):
    with pytest.raises(ValueError):
        data_loader.load_historical_market_data(
            symbol="EUR/USD",
            start_date="2026-02-01",
            end_date="2026-01-01",
        )


def test_loader_rejects_invalid_warmup_count():
    with pytest.raises(ValueError):
        data_loader.load_historical_market_data(
            symbol="EUR/USD",
            start_date="2026-01-01",
            end_date="2026-01-31",
            warmup_candle_count=-1,
        )


def test_loader_rejects_insufficient_candles(monkeypatch):
    def fake_fetch_candles(**kwargs):
        return fake_response(
            kwargs["timeframe"],
            make_candles(5),
        )

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    with pytest.raises(ValueError, match="At least 10"):
        data_loader.load_historical_market_data(
            symbol="EUR/USD",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )


def test_loader_rejects_unsorted_candles(monkeypatch):
    candles = make_candles(20)
    candles[0], candles[1] = candles[1], candles[0]

    def fake_fetch_candles(**kwargs):
        return fake_response(
            kwargs["timeframe"],
            candles,
        )

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    with pytest.raises(ValueError, match="strictly increasing"):
        data_loader.load_historical_market_data(
            symbol="EUR/USD",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )


def test_loader_rejects_duplicate_timestamps(monkeypatch):
    candles = make_candles(20)
    candles[1]["timestamp"] = candles[0]["timestamp"]

    def fake_fetch_candles(**kwargs):
        return fake_response(
            kwargs["timeframe"],
            candles,
        )

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    with pytest.raises(ValueError, match="strictly increasing"):
        data_loader.load_historical_market_data(
            symbol="EUR/USD",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )


def test_loader_rejects_invalid_ohlc(monkeypatch):
    candles = make_candles(20)
    candles[0]["high"] = 1.0900

    def fake_fetch_candles(**kwargs):
        return fake_response(
            kwargs["timeframe"],
            candles,
        )

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    with pytest.raises(ValueError, match="high is inconsistent"):
        data_loader.load_historical_market_data(
            symbol="EUR/USD",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )


def test_loader_rejects_stale_historical_data(monkeypatch):
    def fake_fetch_candles(**kwargs):
        response = fake_response(kwargs["timeframe"])
        response["stale"] = True
        return response

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    with pytest.raises(ValueError, match="Stale historical data"):
        data_loader.load_historical_market_data(
            symbol="EUR/USD",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )


def test_loader_counts_warmup_candles(monkeypatch):
    from datetime import datetime, timedelta, timezone

    start = datetime(
    2025, 12, 31, 21, 30,
    tzinfo=timezone.utc,
)

    candles = []

    for i in range(20):
        timestamp = start + timedelta(minutes=15 * i)

        candles.append({
            "timestamp": timestamp.isoformat(),
            "open": 1.1000,
            "high": 1.1050,
            "low": 1.0950,
            "close": 1.1020,
            "volume": 100,
        })

    def fake_fetch_candles(**kwargs):
        return fake_response(
            kwargs["timeframe"],
            candles,
        )

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    result = data_loader.load_historical_market_data(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-31",
        warmup_candle_count=10,
    )

    assert result.warmup_candles["15M"] == 10


def test_loader_returns_total_candle_count(monkeypatch):
    def fake_fetch_candles(**kwargs):
        return fake_response(
            kwargs["timeframe"],
            make_candles(20),
        )

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    result = data_loader.load_historical_market_data(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    assert result.total_candles == 80

def test_loader_fetches_conversion_symbols(monkeypatch):
    calls = []

    def fake_fetch_candles(**kwargs):
        calls.append(kwargs)

        return fake_response(kwargs["timeframe"])

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    result = data_loader.load_historical_market_data(
        symbol="EUR/GBP",
        start_date="2026-01-01",
        end_date="2026-01-31",
        conversion_symbols=["GBP/USD"],
    )

    conversion_calls = [
        call for call in calls
        if call["symbol"] == "GBP/USD"
    ]

    assert len(conversion_calls) == 1
    assert conversion_calls[0]["timeframe"] == "M15"

    assert "GBP/USD" in result.conversion_data
    assert len(result.conversion_data["GBP/USD"]) == 120


def test_loader_deduplicates_conversion_symbols(monkeypatch):
    calls = []

    def fake_fetch_candles(**kwargs):
        calls.append(kwargs)
        return fake_response(kwargs["timeframe"])

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    result = data_loader.load_historical_market_data(
        symbol="EUR/GBP",
        start_date="2026-01-01",
        end_date="2026-01-31",
        conversion_symbols=[
            "GBP/USD",
            "GBP/USD",
            " gbp/usd ",
        ],
    )

    conversion_calls = [
        call for call in calls
        if call["symbol"] == "GBP/USD"
    ]

    assert len(conversion_calls) == 1
    assert list(result.conversion_data) == ["GBP/USD"]


@pytest.mark.parametrize(
    "symbols",
    [
        "GBP/USD",
        ["INVALID/PAIR"],
        [""],
        [123],
    ],
)
def test_loader_rejects_invalid_conversion_symbols(symbols):
    with pytest.raises(ValueError):
        data_loader.load_historical_market_data(
            symbol="EUR/GBP",
            start_date="2026-01-01",
            end_date="2026-01-31",
            conversion_symbols=symbols,
        )


def test_loader_rejects_stale_conversion_data(monkeypatch):
    def fake_fetch_candles(**kwargs):
        response = fake_response(kwargs["timeframe"])

        if kwargs["symbol"] == "GBP/USD":
            response["stale"] = True

        return response

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    with pytest.raises(
        ValueError,
        match="Stale historical conversion data",
    ):
        data_loader.load_historical_market_data(
            symbol="EUR/GBP",
            start_date="2026-01-01",
            end_date="2026-01-31",
            conversion_symbols=["GBP/USD"],
        )


def test_loader_rejects_malformed_conversion_candles(monkeypatch):
    def fake_fetch_candles(**kwargs):
        candles = make_candles(20)

        if kwargs["symbol"] == "GBP/USD":
            candles[0]["close"] = float("nan")

        return fake_response(
            kwargs["timeframe"],
            candles,
        )

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    with pytest.raises(ValueError, match="must be finite"):
        data_loader.load_historical_market_data(
            symbol="EUR/GBP",
            start_date="2026-01-01",
            end_date="2026-01-31",
            conversion_symbols=["GBP/USD"],
        )

def test_loader_separates_provider_and_canonical_symbols(
    monkeypatch,
):
    calls = []

    def fake_fetch_candles(**kwargs):
        calls.append(kwargs)
        return fake_response(kwargs["timeframe"])

    monkeypatch.setattr(
        data_loader,
        "fetch_candles",
        fake_fetch_candles,
    )

    result = data_loader.load_historical_market_data(
        symbol="EUR/USD",
        market_data_symbol="EURUSD",
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    assert result.symbol == "EURUSD"

    assert all(
        call["symbol"] == "EUR/USD"
        for call in calls
    )
