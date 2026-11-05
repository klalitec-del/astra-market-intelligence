from datetime import datetime, timedelta, timezone

import pytest

from app.backtesting.models import BacktestConfig
from app.backtesting import strategy


UTC = timezone.utc


def make_candles(count, start, interval):
    candles = []

    for index in range(count):
        timestamp = start + interval * index

        candles.append({
            "timestamp": timestamp.isoformat(),
            "open": 1.1000,
            "high": 1.1020,
            "low": 1.0980,
            "close": 1.1010,
        })

    return candles


def make_timeframe_data():
    return {
        "1D": make_candles(
            12,
            datetime(2025, 12, 20, tzinfo=UTC),
            timedelta(days=1),
        ),
        "4H": make_candles(
            20,
            datetime(2025, 12, 28, tzinfo=UTC),
            timedelta(hours=4),
        ),
        "1H": make_candles(
            20,
            datetime(2025, 12, 31, tzinfo=UTC),
            timedelta(hours=1),
        ),
        "15M": make_candles(
            20,
            datetime(2026, 1, 1, 0, 0, tzinfo=UTC),
            timedelta(minutes=15),
        ),
    }


def make_daily_closes(candles):
    return {
        candle["timestamp"]: (
            datetime.fromisoformat(candle["timestamp"])
            + timedelta(days=1)
        )
        for candle in candles
    }


def test_strategy_rejects_missing_timeframe():
    data = make_timeframe_data()
    del data["1H"]

    with pytest.raises(ValueError, match="Missing timeframe"):
        strategy.evaluate_strategy(
            data,
            datetime(2026, 1, 2, 0, tzinfo=UTC),
            BacktestConfig(),
        )


def test_strategy_rejects_naive_decision_time():
    with pytest.raises(ValueError, match="timezone-aware"):
        strategy.evaluate_strategy(
            make_timeframe_data(),
            datetime(2026, 1, 2),
            BacktestConfig(),
        )


def test_strategy_rejects_invalid_config():
    with pytest.raises(ValueError, match="BacktestConfig"):
        strategy.evaluate_strategy(
            make_timeframe_data(),
            datetime(2026, 1, 2, tzinfo=UTC),
            {},
        )


def test_strategy_returns_no_signal_with_insufficient_candles():
    data = make_timeframe_data()
    data["15M"] = data["15M"][:5]

    result = strategy.evaluate_strategy(
        data,
        datetime(2026, 1, 2, tzinfo=UTC),
        BacktestConfig(),
        make_daily_closes(data["1D"]),
    )

    assert result["signal_found"] is False
    assert result["status"] == "no_signal"
    assert "15M" in result["reason"]


def test_strategy_uses_only_completed_candles(monkeypatch):
    data = make_timeframe_data()

    decision_time = datetime(
        2026, 1, 1, 3, 0, tzinfo=UTC
    )

    captured = {}

    def fake_market_analysis(timeframe_data):
        captured["market_data"] = timeframe_data
        return {
            "higher_timeframe_bias": "bullish",
            "alignment": "fully_aligned",
            "timeframe_analyses": {
                "15M": {
                    "events": [{
                        "type": "BOS",
                        "direction": "bullish",
                    }]
                }
            },
        }

    def fake_support_resistance(candles):
        captured["sr_data"] = candles
        return {"zones": []}

    def fake_trade_setup(**kwargs):
        captured["setup_args"] = kwargs
        return {
            "setup_found": False,
            "reason": "Test: no suitable zone.",
            "setup": None,
        }

    monkeypatch.setattr(
        strategy,
        "analyze_multiple_timeframes",
        fake_market_analysis,
    )

    monkeypatch.setattr(
        strategy,
        "analyze_support_resistance",
        fake_support_resistance,
    )

    monkeypatch.setattr(
        strategy,
        "generate_trade_setup",
        fake_trade_setup,
    )

    result = strategy.evaluate_strategy(
        data,
        decision_time,
        BacktestConfig(),
        make_daily_closes(data["1D"]),
    )

    # A 15M candle opening at 02:45 closes at 03:00.
    # The candle opening at 03:00 must not be available.
    available_15m = captured["market_data"]["15M"]

    assert available_15m[-1]["timestamp"] == (
        datetime(
            2026, 1, 1, 2, 45, tzinfo=UTC
        ).isoformat()
    )

    assert all(
        datetime.fromisoformat(candle["timestamp"])
        + timedelta(minutes=15)
        <= decision_time
        for candle in available_15m
    )

    assert result["signal_found"] is False
    assert result["reason"] == "Test: no suitable zone."


def test_strategy_uses_existing_config_values(monkeypatch):
    data = make_timeframe_data()

    captured = {}

    monkeypatch.setattr(
        strategy,
        "analyze_multiple_timeframes",
        lambda data: {"higher_timeframe_bias": "bullish"},
    )

    monkeypatch.setattr(
        strategy,
        "analyze_support_resistance",
        lambda candles: {"zones": []},
    )

    def fake_setup(**kwargs):
        captured.update(kwargs)
        return {
            "setup_found": False,
            "reason": "No setup.",
            "setup": None,
        }

    monkeypatch.setattr(
        strategy,
        "generate_trade_setup",
        fake_setup,
    )

    config = BacktestConfig(
        min_risk_reward=3.0,
        zone_proximity_pct=0.003,
        stop_buffer_pct=0.002,
    )

    strategy.evaluate_strategy(
        data,
        datetime(2026, 1, 2, tzinfo=UTC),
        config,
        make_daily_closes(data["1D"]),
    )

    assert captured["min_risk_reward"] == 3.0
    assert captured["zone_proximity_pct"] == 0.003
    assert captured["stop_buffer_pct"] == 0.002