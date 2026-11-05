from datetime import datetime, timezone

from app.backtesting.models import (
    BacktestConfig,
    BacktestResult,
    PendingOrder,
    Trade,
)


def test_backtest_config_defaults():
    config = BacktestConfig()

    assert config.symbol == "EUR/USD"
    assert config.initial_balance == 10_000.0
    assert config.pending_order_expiry_candles == 16
    assert config.min_risk_reward == 2.0


def test_pending_order_defaults_to_pending():
    now = datetime.now(timezone.utc)

    order = PendingOrder(
        order_id="ORDER-001",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.0855,
        stop_loss=1.0830,
        take_profit=1.0920,
        quantity=0.05,
        placed_at=now,
        expires_at_index=116,
        signal_timestamp=now,
    )

    assert order.status == "pending"
    assert order.direction == "BUY"


def test_trade_defaults_to_open():
    now = datetime.now(timezone.utc)

    trade = Trade(
        trade_id="TRADE-001",
        order_id="ORDER-001",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.0855,
        stop_loss=1.0830,
        take_profit=1.0920,
        opened_at=now,
        quantity=0.01,
    )

    assert trade.status == "open"
    assert trade.net_profit == 0.0
    assert trade.closed_at is None


def test_backtest_result_defaults():
    result = BacktestResult(
        symbol="EUR/USD",
        initial_balance=10_000.0,
        final_balance=10_000.0,
    )

    assert result.total_orders == 0
    assert result.filled_orders == 0
    assert result.trades == []
    assert result.metrics == {}
    assert result.warnings == []


def test_backtest_config_has_broker_name():
    config = BacktestConfig()

    assert config.broker_name == "default"


def test_backtest_config_has_account_currency():
    config = BacktestConfig()

    assert config.account_currency == "USD"


def test_backtest_config_accepts_custom_broker_and_currency():
    config = BacktestConfig(
        broker_name="Exness",
        account_currency="EUR",
    )

    assert config.broker_name == "Exness"
    assert config.account_currency == "EUR"
