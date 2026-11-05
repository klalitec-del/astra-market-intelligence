from datetime import datetime, timedelta, timezone

import pytest

from app.backtesting.currency_conversion import (
    ConversionLeg,
    find_conversion_route,
    get_conversion_rate,
)


def make_candles(
    start_time: datetime,
    count: int,
    close_price: float,
):
    candles = []

    for index in range(count):
        timestamp = start_time + timedelta(minutes=15 * index)

        candles.append({
            "timestamp": timestamp.isoformat(),
            "open": close_price,
            "high": close_price,
            "low": close_price,
            "close": close_price,
        })

    return candles


def test_same_currency_returns_one():
    rate = get_conversion_rate(
        "USD",
        "USD",
        datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        {},
    )

    assert rate == 1.0


def test_direct_conversion():
    route = find_conversion_route(
        "EUR",
        "USD",
    )

    assert route == [
        ConversionLeg("EUR/USD")
    ]


def test_inverse_conversion():
    route = find_conversion_route(
        "USD",
        "EUR",
    )

    assert route == [
        ConversionLeg("EUR/USD", inverted=True)
    ]


def test_cross_conversion():
    route = find_conversion_route(
        "AUD",
        "JPY",
    )

    assert route == [
        ConversionLeg("AUD/USD"),
        ConversionLeg("USD/JPY"),
    ]


def test_unsupported_conversion_raises_error():
    with pytest.raises(ValueError):
        find_conversion_route(
            "NGN",
            "XYZ",
        )


def test_direct_conversion_rate():
    decision_time = datetime(
        2026, 1, 1, 12, 30, tzinfo=timezone.utc
    )

    candles = make_candles(
        datetime(2026, 1, 1, 11, 30, tzinfo=timezone.utc),
        4,
        1.10,
    )

    rate = get_conversion_rate(
        "EUR",
        "USD",
        decision_time,
        {"EUR/USD": candles},
    )

    assert rate == pytest.approx(1.10)


def test_inverse_conversion_rate():
    decision_time = datetime(
        2026, 1, 1, 12, 30, tzinfo=timezone.utc
    )

    candles = make_candles(
        datetime(2026, 1, 1, 11, 30, tzinfo=timezone.utc),
        4,
        1.10,
    )

    rate = get_conversion_rate(
        "USD",
        "EUR",
        decision_time,
        {"EUR/USD": candles},
    )

    assert rate == pytest.approx(1 / 1.10)


def test_cross_conversion_rate():
    decision_time = datetime(
        2026, 1, 1, 12, 30, tzinfo=timezone.utc
    )

    start_time = datetime(
        2026, 1, 1, 11, 30, tzinfo=timezone.utc
    )

    conversion_data = {
        "AUD/USD": make_candles(
            start_time,
            4,
            0.70,
        ),
        "USD/JPY": make_candles(
            start_time,
            4,
            150.0,
        ),
    }

    rate = get_conversion_rate(
        "AUD",
        "JPY",
        decision_time,
        conversion_data,
    )

    assert rate == pytest.approx(105.0)


def test_incomplete_conversion_candle_is_not_used():
    decision_time = datetime(
        2026, 1, 1, 12, 29, 59, tzinfo=timezone.utc
    )

    candles = make_candles(
        datetime(2026, 1, 1, 12, 15, tzinfo=timezone.utc),
        1,
        1.20,
    )

    with pytest.raises(ValueError):
        get_conversion_rate(
            "EUR",
            "USD",
            decision_time,
            {"EUR/USD": candles},
        )


def test_missing_conversion_data_raises_error():
    decision_time = datetime(
        2026, 1, 1, 12, 30, tzinfo=timezone.utc
    )

    with pytest.raises(ValueError):
        get_conversion_rate(
            "EUR",
            "USD",
            decision_time,
            {},
        )


def test_naive_decision_time_is_rejected():
    with pytest.raises(ValueError):
        get_conversion_rate(
            "EUR",
            "USD",
            datetime(2026, 1, 1, 12, 30),
            {},
        )