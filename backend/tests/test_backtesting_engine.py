import pytest

from app.backtesting.engine import BacktestEngine
from app.backtesting.models import BacktestConfig
from app.backtesting.instruments import InstrumentSpec, TradingSession
from app.backtesting.data_loader import HistoricalMarketData
from app.backtesting.models import Trade
from datetime import datetime
from app.backtesting.models import PendingOrder


@pytest.fixture
def config():
    return BacktestConfig(
        symbol="EUR/USD",
        initial_balance=10000.0,
    )


@pytest.fixture
def instrument():
    return InstrumentSpec(
        symbol="EUR/USD",
        asset_class="forex",
        contract_size=100000,
        tick_size=0.00001,
        price_precision=5,
        min_quantity=0.01,
        max_quantity=100,
        quantity_step=0.01,
        profit_currency="USD",
    )


def test_engine_initializes_successfully(config, instrument):
    engine = BacktestEngine(config, instrument)

    assert engine.config is config
    assert engine.instrument is instrument
    assert engine.balance == 10000.0
    assert engine.result is None


def test_engine_rejects_invalid_config(instrument):
    with pytest.raises(ValueError):
        BacktestEngine({}, instrument)


def test_engine_rejects_invalid_instrument(config):
    with pytest.raises(ValueError):
        BacktestEngine(config, {})


def test_engine_rejects_symbol_mismatch(config):
    other_instrument = InstrumentSpec(
        symbol="GBP/USD",
        asset_class="forex",
        contract_size=100000,
        tick_size=0.00001,
        price_precision=5,
        min_quantity=0.01,
        max_quantity=100,
        quantity_step=0.01,
        profit_currency="USD",
    )

    with pytest.raises(ValueError):
        BacktestEngine(config, other_instrument)


@pytest.mark.parametrize("balance", [0, -100, float("inf"), float("nan")])
def test_engine_rejects_invalid_initial_balance(instrument, balance):
    config = BacktestConfig(initial_balance=balance)

    with pytest.raises(ValueError):
        BacktestEngine(config, instrument)


@pytest.fixture
def engine(config, instrument):
    return BacktestEngine(config, instrument)

def test_build_timeline(engine, market_data):
    timeline = engine.build_timeline(market_data)

    assert len(timeline) == 1
    assert timeline[0]["index"] == 0
    assert timeline[0]["candle"]["timestamp"] == (
        "2026-01-01T00:00:00+00:00"
    )
    assert timeline[0]["close_time"].isoformat() == (
        "2026-01-01T00:15:00+00:00"
    )


def test_build_timeline_rejects_invalid_data(engine):
    with pytest.raises(ValueError):
        engine.build_timeline({})


def test_build_timeline_rejects_symbol_mismatch(engine):
    market_data = HistoricalMarketData(
        symbol="GBP/USD",
        start_date="2026-01-01",
        end_date="2026-01-31",
        timeframe_data={"15M": []},
    )

    with pytest.raises(ValueError):
        engine.build_timeline(market_data)

@pytest.fixture
def market_data():
    return HistoricalMarketData(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-31",
        timeframe_data={
            "15M": [
    {
        "timestamp": "2026-01-01T00:00:00+00:00",
        "open": 1.1000,
        "high": 1.1050,
        "low": 1.0950,
        "close": 1.1020,
    }
],
            "1H": [],
            "4H": [],
            "1D": [],
        },
        warnings=["Test warning"],
    )



def test_process_open_trades_requires_initialized_result(engine):
    candle = {
        "open": 1.1000,
        "high": 1.1050,
        "low": 1.0950,
        "close": 1.1020,
    }

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    with pytest.raises(ValueError):
        engine.process_open_trades(candle, timestamp)


def test_process_pending_orders_requires_initialized_result(engine):
    candle = {
        "open": 1.1000,
        "high": 1.1050,
        "low": 1.0950,
        "close": 1.1020,
    }

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    with pytest.raises(ValueError):
        engine.process_pending_orders(candle, timestamp)


def test_process_pending_orders_fills_buy_order(engine, market_data):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-001",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    candle = {
        "open": 1.1010,
        "high": 1.1020,
        "low": 1.0990,
        "close": 1.1005,
    }

    candle_close_time = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    filled_trades = engine.process_pending_orders(
        candle,
        candle_close_time,
    )

    assert len(filled_trades) == 1
    assert order.status == "filled"
    assert filled_trades[0].direction == "BUY"
    assert filled_trades[0].entry_price == 1.1000
    assert len(engine.result.trades) == 1
    assert engine.result.filled_orders == 1


def test_process_pending_orders_fills_sell_order(engine, market_data):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-002",
        symbol="EUR/USD",
        direction="SELL",
        entry_price=1.1000,
        stop_loss=1.1050,
        take_profit=1.0900,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    candle = {
        "open": 1.0990,
        "high": 1.1010,
        "low": 1.0980,
        "close": 1.1005,
    }

    candle_close_time = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    filled_trades = engine.process_pending_orders(
        candle,
        candle_close_time,
    )

    assert len(filled_trades) == 1
    assert order.status == "filled"
    assert filled_trades[0].direction == "SELL"
    assert filled_trades[0].entry_price == 1.1000
    assert engine.result.filled_orders == 1

def test_pending_order_remains_pending_when_price_does_not_reach_entry(
    engine, market_data
):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-003",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.0900,
        stop_loss=1.0850,
        take_profit=1.1000,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    candle = {
        "open": 1.1000,
        "high": 1.1050,
        "low": 1.0950,
        "close": 1.1020,
    }

    candle_close_time = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    filled_trades = engine.process_pending_orders(
        candle,
        candle_close_time,
    )

    assert filled_trades == []
    assert order.status == "pending"
    assert engine.result.trades == []
    assert engine.result.filled_orders == 0

def test_filled_order_does_not_create_duplicate_trade(
    engine, market_data
):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-004",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    candle = {
        "open": 1.1010,
        "high": 1.1020,
        "low": 1.0990,
        "close": 1.1005,
    }

    candle_close_time = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    first_result = engine.process_pending_orders(
        candle,
        candle_close_time,
    )

    second_result = engine.process_pending_orders(
        candle,
        candle_close_time,
    )

    assert len(first_result) == 1
    assert second_result == []
    assert len(engine.result.trades) == 1
    assert engine.result.filled_orders == 1


def test_pending_order_does_not_expire_on_final_eligible_candle(
    engine, market_data
):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-005",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    expired = engine.process_expired_orders(16)

    assert expired == []
    assert order.status == "pending"
    assert engine.result.expired_orders == 0


def test_pending_order_expires_after_final_eligible_candle(
    engine, market_data
):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-006",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    expired = engine.process_expired_orders(17)

    assert len(expired) == 1
    assert order.status == "expired"
    assert engine.result.expired_orders == 1


def test_filled_order_does_not_expire(engine, market_data):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-007",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
        status="filled",
    )

    engine.result.pending_orders.append(order)

    expired = engine.process_expired_orders(17)

    assert expired == []
    assert order.status == "filled"
    assert engine.result.expired_orders == 0

def test_buy_order_fill_respects_configured_spread(engine, market_data):
    engine.config.spread_price = 0.00020
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="SPREAD-BUY",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    candle = {
        "open": 1.10005,
        "high": 1.1010,
        "low": 1.0998,
        "close": 1.1002,
    }

    filled = engine.process_pending_orders(
        candle,
        datetime.fromisoformat("2026-01-01T00:15:00+00:00"),
    )

    assert len(filled) == 1
    assert filled[0].entry_price == pytest.approx(1.1000)


def test_sell_order_fill_respects_configured_spread(engine, market_data):
    engine.config.spread_price = 0.00020
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="SPREAD-SELL",
        symbol="EUR/USD",
        direction="SELL",
        entry_price=1.1000,
        stop_loss=1.1050,
        take_profit=1.0900,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    candle = {
        "open": 1.09995,
        "high": 1.1002,
        "low": 1.0990,
        "close": 1.0995,
    }

    filled = engine.process_pending_orders(
        candle,
        datetime.fromisoformat("2026-01-01T00:15:00+00:00"),
    )

    assert len(filled) == 1
    assert filled[0].entry_price == pytest.approx(1.1000)

def test_buy_trade_exit_applies_spread_and_slippage(engine, market_data):
    engine.config.spread_price = 0.00020
    engine.config.slippage_price = 0.00010
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    trade = Trade(
        trade_id="TRADE-001",
        order_id="ORDER-001",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        opened_at=timestamp,
        quantity=0.01,
    )

    engine.result.trades.append(trade)

    candle = {
        "open": 1.1000,
        "high": 1.1010,
        "low": 1.0940,
        "close": 1.0960,
    }

    closed = engine.process_open_trades(
        candle,
        datetime.fromisoformat("2026-01-01T00:15:00+00:00"),
    )

    assert len(closed) == 1
    assert trade.status == "loss"
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_price == pytest.approx(1.0949)

def test_sell_trade_exit_applies_spread_and_slippage(
    engine, market_data
):
    engine.config.spread_price = 0.00020
    engine.config.slippage_price = 0.00010
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    trade = Trade(
        trade_id="TRADE-002",
        order_id="ORDER-002",
        symbol="EUR/USD",
        direction="SELL",
        entry_price=1.1000,
        stop_loss=1.1050,
        take_profit=1.0900,
        opened_at=timestamp,
        quantity=0.01,
    )

    engine.result.trades.append(trade)

    candle = {
        "open": 1.1000,
        "high": 1.1060,
        "low": 1.0990,
        "close": 1.1040,
    }

    closed = engine.process_open_trades(
        candle,
        datetime.fromisoformat("2026-01-01T00:15:00+00:00"),
    )

    assert len(closed) == 1
    assert trade.status == "loss"
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_price == pytest.approx(1.1051)

def test_balance_updates_after_trade_closes(engine, market_data):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    trade = Trade(
        trade_id="TRADE-003",
        order_id="ORDER-003",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        opened_at=timestamp,
        quantity=0.01,
    )

    engine.result.trades.append(trade)

    candle = {
        "open": 1.1000,
        "high": 1.1120,
        "low": 1.0990,
        "close": 1.1110,
    }

    closed = engine.process_open_trades(
        candle,
        datetime.fromisoformat("2026-01-01T00:15:00+00:00"),
    )

    assert len(closed) == 1
    assert trade.status == "win"
    assert engine.balance == pytest.approx(
        engine.config.initial_balance + trade.net_profit
    )
    assert engine.result.final_balance == pytest.approx(engine.balance)


def test_newly_filled_trade_is_not_exited_on_same_candle(
    engine,
    market_data,
):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-SAME-CANDLE",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=16,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(order)

    candle = {
        "open": 1.1010,
        "high": 1.1020,
        "low": 1.0940,
        "close": 1.1005,
    }

    candle_close_time = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    # Check trades that were already open before this candle.
    engine.process_open_trades(candle, candle_close_time)

    # Process the pending order after checking existing trades.
    filled_trades = engine.process_pending_orders(
        candle,
        candle_close_time,
    )

    assert len(filled_trades) == 1
    assert order.status == "filled"
    assert filled_trades[0].status == "open"
    assert filled_trades[0].exit_price is None


def test_process_strategy_signal_creates_pending_order(
    engine,
    market_data,
    monkeypatch,
):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    fake_signal = {
        "signal_found": True,
        "signal_timestamp": timestamp,
        "setup": {
            "direction": "BUY",
            "entry_zone": {
                "midpoint": 1.1000,
            },
            "stop_loss": 1.0950,
            "take_profit": 1.1100,
        },
    }

    monkeypatch.setattr(
        "app.backtesting.engine.evaluate_strategy",
        lambda **kwargs: fake_signal.copy(),
    )

    result = engine.process_strategy_signal(
        market_data=market_data,
        decision_time=timestamp,
        candle_index=10,
    )

    assert result["order_created"] is True
    assert len(engine.result.pending_orders) == 1

    order = engine.result.pending_orders[0]

    assert order.direction == "BUY"
    assert order.entry_price == 1.1000
    assert order.stop_loss == 1.0950
    assert order.take_profit == 1.1100
    assert order.quantity == engine.config.lot_size
    assert order.expires_at_index == 26
    assert engine.result.total_signals == 1
    assert engine.result.total_orders == 1


def test_process_strategy_signal_rejects_duplicate_pending_order(
    engine,
    market_data,
    monkeypatch,
):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    existing_order = PendingOrder(
        order_id="ORDER-EXISTING",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=timestamp,
        expires_at_index=26,
        signal_timestamp=timestamp,
    )

    engine.result.pending_orders.append(existing_order)

    fake_signal = {
        "signal_found": True,
        "signal_timestamp": timestamp,
        "setup": {
            "direction": "BUY",
            "entry_zone": {"midpoint": 1.1000},
            "stop_loss": 1.0950,
            "take_profit": 1.1100,
        },
    }

    monkeypatch.setattr(
        "app.backtesting.engine.evaluate_strategy",
        lambda **kwargs: fake_signal.copy(),
    )

    result = engine.process_strategy_signal(
        market_data=market_data,
        decision_time=timestamp,
        candle_index=10,
    )

    assert result["order_created"] is False
    assert len(engine.result.pending_orders) == 1
    assert engine.result.total_signals == 1
    assert engine.result.total_orders == 0


def test_run_initializes_and_returns_result(engine, market_data):
    result = engine.run(market_data)

    assert result is engine.result
    assert result.symbol == "EUR/USD"
    assert result.initial_balance == 10000.0
    assert result.final_balance == 10000.0
    assert result.total_candles == market_data.total_candles


def test_run_does_not_fill_order_on_signal_candle(
    engine,
    monkeypatch,
):
    market_data = HistoricalMarketData(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-01",
        timeframe_data={
            "15M": [
                {
                    "timestamp": "2026-01-01T00:00:00+00:00",
                    "open": 1.1000,
                    "high": 1.1020,
                    "low": 1.0990,
                    "close": 1.1010,
                },
                {
                    "timestamp": "2026-01-01T00:15:00+00:00",
                    "open": 1.1010,
                    "high": 1.1020,
                    "low": 1.0990,
                    "close": 1.1005,
                },
            ],
            "1H": [],
            "4H": [],
            "1D": [],
        },
    )

    signal_timestamp = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    signal_calls = 0

    def fake_evaluate_strategy(**kwargs):
        nonlocal signal_calls
        signal_calls += 1

        if signal_calls == 1:
            return {
                "signal_found": True,
                "signal_timestamp": signal_timestamp,
                "setup": {
                    "direction": "BUY",
                    "entry_zone": {
                        "midpoint": 1.1000,
                    },
                    "stop_loss": 1.0950,
                    "take_profit": 1.1100,
                },
            }

        return {
            "signal_found": False,
            "reason": "No new signal.",
        }

    monkeypatch.setattr(
        "app.backtesting.engine.evaluate_strategy",
        fake_evaluate_strategy,
    )

    result = engine.run(market_data)

    assert result.total_signals == 1
    assert result.total_orders == 1
    assert result.filled_orders == 1

    order = result.pending_orders[0]

    assert order.status == "filled"

    assert len(result.trades) == 1
    assert result.trades[0].status == "open"

    # The order must fill on the second candle, not the first.
    assert result.trades[0].opened_at == datetime.fromisoformat(
        "2026-01-01T00:30:00+00:00"
    )

    # Performance metrics should be populated automatically.
    assert result.metrics["total_trades"] == 0
    assert result.metrics["open_trades"] == 1
    assert result.metrics["net_profit"] == 0.0
    assert result.metrics["return_percentage"] == 0.0

def test_run_returns_metrics_for_empty_dataset(engine):
    market_data = HistoricalMarketData(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-01",
        timeframe_data={
            "15M": [],
            "1H": [],
            "4H": [],
            "1D": [],
        },
    )

    result = engine.run(market_data)

    assert result.total_candles == 0
    assert result.metrics["total_trades"] == 0
    assert result.metrics["open_trades"] == 0
    assert result.metrics["net_profit"] == 0.0
    assert result.metrics["win_rate"] == 0.0
    assert result.metrics["return_percentage"] == 0.0

def test_engine_converts_realized_profit_to_account_currency():
    config = BacktestConfig(
        symbol="EUR/JPY",
        account_currency="USD",
        initial_balance=10000.0,
    )

    instrument = InstrumentSpec(
        symbol="EUR/JPY",
        asset_class="forex",
        contract_size=100000,
        tick_size=0.001,
        price_precision=3,
        min_quantity=0.01,
        max_quantity=100,
        quantity_step=0.01,
        profit_currency="JPY",
    )

    engine = BacktestEngine(config, instrument)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    market_data = HistoricalMarketData(
        symbol="EUR/JPY",
        start_date="2026-01-01",
        end_date="2026-01-31",
        timeframe_data={"15M": []},
        conversion_data={
            "USD/JPY": [
                {
                    "timestamp": "2026-01-01T00:00:00+00:00",
                    "open": 150.0,
                    "high": 150.5,
                    "low": 149.5,
                    "close": 150.0,
                }
            ]
        },
    )

    engine.initialize_result(market_data)

    trade = Trade(
        trade_id="TRADE-CONVERSION-001",
        order_id="ORDER-CONVERSION-001",
        symbol="EUR/JPY",
        direction="BUY",
        entry_price=160.0,
        stop_loss=159.0,
        take_profit=161.0,
        opened_at=timestamp,
        quantity=0.01,
    )

    engine.result.trades.append(trade)

    candle = {
        "open": 160.0,
        "high": 162.0,
        "low": 159.5,
        "close": 161.5,
    }

    closed = engine.process_open_trades(
        candle,
        datetime.fromisoformat(
            "2026-01-01T00:15:00+00:00"
        ),
    )

    # Gross profit: 1,000 JPY.
    # Converted profit: 1,000 / 150 USD.
    # Gross profit converted from 1,000 JPY to USD.
    assert len(closed) == 1
    assert trade.status == "win"
    assert trade.gross_profit == pytest.approx(1000.0 / 150.0)
    assert trade.net_profit == pytest.approx(1000.0 / 150.0)
    assert engine.balance == pytest.approx(
        10000.0 + 1000.0 / 150.0
    )


def test_engine_converts_unrealized_profit_to_account_currency():
    config = BacktestConfig(
        symbol="EUR/JPY",
        account_currency="USD",
        initial_balance=10000.0,
    )

    instrument = InstrumentSpec(
        symbol="EUR/JPY",
        asset_class="forex",
        contract_size=100000,
        tick_size=0.001,
        price_precision=3,
        min_quantity=0.01,
        max_quantity=100,
        quantity_step=0.01,
        profit_currency="JPY",
    )

    engine = BacktestEngine(config, instrument)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    market_data = HistoricalMarketData(
        symbol="EUR/JPY",
        start_date="2026-01-01",
        end_date="2026-01-31",
        timeframe_data={"15M": []},
        conversion_data={
            "USD/JPY": [
                {
                    "timestamp": "2026-01-01T00:00:00+00:00",
                    "open": 150.0,
                    "high": 150.5,
                    "low": 149.5,
                    "close": 150.0,
                }
            ]
        },
    )

    engine.initialize_result(market_data)

    trade = Trade(
        trade_id="TRADE-CONVERSION-002",
        order_id="ORDER-CONVERSION-002",
        symbol="EUR/JPY",
        direction="BUY",
        entry_price=160.0,
        stop_loss=159.0,
        take_profit=162.0,
        opened_at=timestamp,
        quantity=0.01,
    )

    engine.result.trades.append(trade)

    candle = {"close": 161.0}

    snapshot = engine.record_equity_snapshot(
        candle,
        datetime.fromisoformat(
            "2026-01-01T00:15:00+00:00"
        ),
    )

    # Unrealized profit: 1,000 JPY / 150 = USD equivalent.
    assert snapshot.unrealized_profit == pytest.approx(
        1000.0 / 150.0
    )
    assert snapshot.equity == pytest.approx(
        10000.0 + 1000.0 / 150.0
    )


def test_same_currency_conversion_does_not_require_conversion_data(
    engine,
    market_data,
):
    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    rate = engine.get_profit_conversion_rate(timestamp)

    assert rate == 1.0


def test_engine_rejects_missing_conversion_data():
    config = BacktestConfig(
        symbol="EUR/JPY",
        account_currency="USD",
        initial_balance=10000.0,
    )

    instrument = InstrumentSpec(
        symbol="EUR/JPY",
        asset_class="forex",
        contract_size=100000,
        tick_size=0.001,
        price_precision=3,
        min_quantity=0.01,
        max_quantity=100,
        quantity_step=0.01,
        profit_currency="JPY",
    )

    engine = BacktestEngine(config, instrument)

    market_data = HistoricalMarketData(
        symbol="EUR/JPY",
        start_date="2026-01-01",
        end_date="2026-01-31",
        timeframe_data={"15M": []},
        conversion_data={},
    )

    engine.initialize_result(market_data)

    timestamp = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    with pytest.raises(ValueError):
        engine.get_profit_conversion_rate(timestamp)

# ============================================================
# TRADING SESSION ENFORCEMENT TESTS
# ============================================================

@pytest.fixture
def session_instrument():
    """Instrument with a test-only Thursday trading session."""

    return InstrumentSpec(
        symbol="EUR/USD",
        asset_class="forex",
        contract_size=100000,
        tick_size=0.00001,
        price_precision=5,
        min_quantity=0.01,
        max_quantity=100,
        quantity_step=0.01,
        profit_currency="USD",
        trading_sessions=(
            TradingSession(
                day="Thursday",
                quote_sessions=(("09:00", "17:00"),),
                trade_sessions=(("09:00", "17:00"),),
            ),
        ),
    )


@pytest.fixture
def session_engine(session_instrument):
    """Engine with trading-session enforcement enabled."""

    config = BacktestConfig(
        symbol="EUR/USD",
        initial_balance=10000.0,
        enforce_trading_sessions=True,
        broker_timezone="UTC",
    )

    return BacktestEngine(config, session_instrument)


def test_session_enforcement_is_disabled_by_default(
    config,
    instrument,
):
    engine = BacktestEngine(config, instrument)

    assert config.enforce_trading_sessions is False
    assert engine.session_manager is None


def test_session_enforcement_requires_broker_timezone(
    session_instrument,
):
    config = BacktestConfig(
        symbol="EUR/USD",
        enforce_trading_sessions=True,
    )

    with pytest.raises(ValueError, match="broker_timezone"):
        BacktestEngine(config, session_instrument)


def test_session_enforcement_requires_instrument_schedule(
    instrument,
):
    config = BacktestConfig(
        symbol="EUR/USD",
        enforce_trading_sessions=True,
        broker_timezone="UTC",
    )

    with pytest.raises(ValueError, match="trading-session"):
        BacktestEngine(config, instrument)


def test_strategy_signal_is_rejected_when_market_is_closed(
    session_engine,
    market_data,
    monkeypatch,
):
    session_engine.initialize_result(market_data)

    closed_time = datetime.fromisoformat(
        "2026-01-01T08:15:00+00:00"
    )

    def unexpected_strategy_call(**kwargs):
        pytest.fail(
            "Strategy evaluation should not run "
            "when the trading session is closed."
        )

    monkeypatch.setattr(
        "app.backtesting.engine.evaluate_strategy",
        unexpected_strategy_call,
    )

    result = session_engine.process_strategy_signal(
        market_data=market_data,
        decision_time=closed_time,
        candle_index=10,
    )

    assert result["signal_found"] is False
    assert result["order_created"] is False
    assert result["order_rejection_reason"] == (
        "Trading session is closed."
    )

    assert session_engine.result.pending_orders == []
    assert session_engine.result.total_orders == 0


def test_pending_order_does_not_fill_when_session_is_closed(
    session_engine,
    market_data,
):
    session_engine.initialize_result(market_data)

    placed_at = datetime.fromisoformat(
        "2026-01-01T07:45:00+00:00"
    )

    order = PendingOrder(
        order_id="SESSION-CLOSED-001",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=placed_at,
        expires_at_index=16,
        signal_timestamp=placed_at,
    )

    session_engine.result.pending_orders.append(order)

    candle = {
        "open": 1.1010,
        "high": 1.1020,
        "low": 1.0990,
        "close": 1.1005,
    }

    candle_close_time = datetime.fromisoformat(
        "2026-01-01T08:15:00+00:00"
    )

    filled = session_engine.process_pending_orders(
        candle,
        candle_close_time,
    )

    assert filled == []
    assert order.status == "pending"
    assert session_engine.result.trades == []
    assert session_engine.result.filled_orders == 0


def test_pending_order_can_fill_when_session_is_open(
    session_engine,
    market_data,
):
    session_engine.initialize_result(market_data)

    placed_at = datetime.fromisoformat(
        "2026-01-01T08:45:00+00:00"
    )

    order = PendingOrder(
        order_id="SESSION-OPEN-001",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=placed_at,
        expires_at_index=16,
        signal_timestamp=placed_at,
    )

    session_engine.result.pending_orders.append(order)

    candle = {
        "open": 1.1010,
        "high": 1.1020,
        "low": 1.0990,
        "close": 1.1005,
    }

    candle_close_time = datetime.fromisoformat(
        "2026-01-01T09:15:00+00:00"
    )

    filled = session_engine.process_pending_orders(
        candle,
        candle_close_time,
    )

    assert len(filled) == 1
    assert order.status == "filled"
    assert filled[0].status == "open"
    assert session_engine.result.filled_orders == 1


def test_open_trades_are_managed_when_session_is_closed(
    session_engine,
    market_data,
):
    session_engine.initialize_result(market_data)

    opened_at = datetime.fromisoformat(
        "2026-01-01T07:00:00+00:00"
    )

    trade = Trade(
        trade_id="SESSION-TRADE-001",
        order_id="SESSION-ORDER-001",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        opened_at=opened_at,
        quantity=0.01,
    )

    session_engine.result.trades.append(trade)

    candle = {
        "open": 1.1000,
        "high": 1.1010,
        "low": 1.0940,
        "close": 1.0960,
    }

    closed_at = datetime.fromisoformat(
        "2026-01-01T08:15:00+00:00"
    )

    closed_trades = session_engine.process_open_trades(
        candle,
        closed_at,
    )

    assert len(closed_trades) == 1
    assert trade.status == "loss"
    assert trade.exit_reason == "stop_loss"
    assert trade.closed_at == closed_at

def test_engine_uses_historical_commission_rates_at_entry_and_exit(
    instrument,
):
    config = BacktestConfig(
        symbol="EUR/USD",
        account_currency="USD",
        commission_currency="EUR",
        commission_per_lot=10.0,
        initial_balance=10000.0,
    )

    engine = BacktestEngine(config, instrument)

    market_data = HistoricalMarketData(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-31",
        timeframe_data={"15M": []},
        conversion_data={
            "EUR/USD": [
                {
                    "timestamp": "2026-01-01T00:00:00+00:00",
                    "open": 1.20,
                    "high": 1.20,
                    "low": 1.20,
                    "close": 1.20,
                },
                {
                    "timestamp": "2026-01-01T00:15:00+00:00",
                    "open": 1.50,
                    "high": 1.50,
                    "low": 1.50,
                    "close": 1.50,
                },
            ]
        },
    )

    engine.initialize_result(market_data)

    entry_time = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    entry_close_time = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    exit_close_time = datetime.fromisoformat(
        "2026-01-01T00:30:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-COMMISSION-001",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=entry_time,
        expires_at_index=16,
        signal_timestamp=entry_time,
    )

    engine.result.pending_orders.append(order)

    entry_candle = {
        "open": 1.1010,
        "high": 1.1020,
        "low": 1.0990,
        "close": 1.1005,
    }

    filled_trades = engine.process_pending_orders(
        entry_candle,
        entry_close_time,
    )

    assert len(filled_trades) == 1

    trade = filled_trades[0]

    # 10 EUR per lot × 0.01 lots × 1.20 USD/EUR.
    assert trade.commission == pytest.approx(0.12)

    exit_candle = {
        "open": 1.1090,
        "high": 1.1120,
        "low": 1.1080,
        "close": 1.1110,
    }

    closed_trades = engine.process_open_trades(
        exit_candle,
        exit_close_time,
    )

    assert len(closed_trades) == 1
    assert trade.status == "win"

    # Entry commission: 0.10 EUR × 1.20 = 0.12 USD.
    # Exit commission: 0.10 EUR × 1.50 = 0.15 USD.
    assert trade.commission == pytest.approx(0.27)

    # Gross profit: (1.11 - 1.10) × 100,000 × 0.01 = $10.
    assert trade.gross_profit == pytest.approx(10.0)
    assert trade.net_profit == pytest.approx(9.73)


def test_engine_uses_snapshot_time_commission_conversion_rate(
    instrument,
):
    config = BacktestConfig(
        symbol="EUR/USD",
        account_currency="USD",
        commission_currency="EUR",
        commission_per_lot=10.0,
        initial_balance=10000.0,
    )

    engine = BacktestEngine(config, instrument)

    market_data = HistoricalMarketData(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-31",
        timeframe_data={"15M": []},
        conversion_data={
            "EUR/USD": [
                {
                    "timestamp": "2026-01-01T00:00:00+00:00",
                    "open": 1.20,
                    "high": 1.20,
                    "low": 1.20,
                    "close": 1.20,
                },
                {
                    "timestamp": "2026-01-01T00:15:00+00:00",
                    "open": 1.50,
                    "high": 1.50,
                    "low": 1.50,
                    "close": 1.50,
                },
            ]
        },
    )

    engine.initialize_result(market_data)

    entry_time = datetime.fromisoformat(
        "2026-01-01T00:00:00+00:00"
    )

    entry_close_time = datetime.fromisoformat(
        "2026-01-01T00:15:00+00:00"
    )

    snapshot_time = datetime.fromisoformat(
        "2026-01-01T00:30:00+00:00"
    )

    order = PendingOrder(
        order_id="ORDER-COMMISSION-002",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        quantity=0.01,
        placed_at=entry_time,
        expires_at_index=16,
        signal_timestamp=entry_time,
    )

    engine.result.pending_orders.append(order)

    entry_candle = {
        "open": 1.1010,
        "high": 1.1020,
        "low": 1.0990,
        "close": 1.1005,
    }

    filled_trades = engine.process_pending_orders(
        entry_candle,
        entry_close_time,
    )

    assert len(filled_trades) == 1

    trade = filled_trades[0]

    assert trade.commission == pytest.approx(0.12)

    snapshot = engine.record_equity_snapshot(
        {"close": 1.1010},
        snapshot_time,
    )

    # Gross unrealized profit: (1.101 - 1.100) × 100,000 × 0.01 = $1.
    # Entry commission already stored: $0.12.
    # Estimated exit commission: 0.10 EUR × 1.50 = $0.15.
    assert snapshot.unrealized_profit == pytest.approx(0.73)
    assert snapshot.equity == pytest.approx(10000.73)


def make_daily_market_data(
    daily_session_closes=None,
):
    return HistoricalMarketData(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-03",
        timeframe_data={
            "15M": [],
            "1H": [],
            "4H": [],
            "1D": [
                {
                    "timestamp": "2026-01-01T00:00:00+00:00",
                    "open": 1.10,
                    "high": 1.12,
                    "low": 1.09,
                    "close": 1.11,
                }
            ],
        },
        daily_session_closes=daily_session_closes or {},
    )


def test_run_rejects_daily_candles_without_session_close_metadata(engine):
    market_data = make_daily_market_data()

    with pytest.raises(ValueError, match="Missing explicit session-close"):
        engine.run(market_data)


def test_run_rejects_missing_daily_session_close_entry(engine):
    market_data = make_daily_market_data(
        daily_session_closes={
            "2026-01-02T00:00:00+00:00": datetime.fromisoformat(
                "2026-01-03T00:00:00+00:00"
            )
        }
    )

    with pytest.raises(ValueError, match="Missing explicit session-close"):
        engine.run(market_data)


def test_run_rejects_extra_daily_session_close_entry(engine):
    market_data = make_daily_market_data(
        daily_session_closes={
            "2026-01-01T00:00:00+00:00": datetime.fromisoformat(
                "2026-01-02T00:00:00+00:00"
            ),
            "2026-01-02T00:00:00+00:00": datetime.fromisoformat(
                "2026-01-03T00:00:00+00:00"
            ),
        }
    )

    with pytest.raises(ValueError, match="without matching candles"):
        engine.run(market_data)


def test_run_rejects_timezone_naive_daily_session_close(engine):
    market_data = make_daily_market_data(
        daily_session_closes={
            "2026-01-01T00:00:00+00:00": datetime(2026, 1, 2)
        }
    )

    with pytest.raises(ValueError, match="must be timezone-aware"):
        engine.run(market_data)


@pytest.mark.parametrize(
    "close_time",
    [
        datetime.fromisoformat("2026-01-01T00:00:00+00:00"),
        datetime.fromisoformat("2025-12-31T23:59:59+00:00"),
    ],
)
def test_run_rejects_daily_session_close_not_after_candle(
    engine,
    close_time,
):
    market_data = make_daily_market_data(
        daily_session_closes={
            "2026-01-01T00:00:00+00:00": close_time
        }
    )

    with pytest.raises(ValueError, match="must be later than"):
        engine.run(market_data)


def test_run_accepts_valid_daily_session_close_metadata(engine):
    market_data = make_daily_market_data(
        daily_session_closes={
            "2026-01-01T00:00:00+00:00": datetime.fromisoformat(
                "2026-01-02T00:00:00+00:00"
            )
        }
    )

    result = engine.run(market_data)

    assert result is engine.result
    assert engine.market_data is market_data


def test_run_rejects_invalid_daily_metadata_before_changing_engine_state(
    engine,
):
    market_data = make_daily_market_data()

    engine.balance = 7500.0

    with pytest.raises(ValueError, match="Missing explicit session-close"):
        engine.run(market_data)

    assert engine.balance == 7500.0
    assert engine.result is None
    assert engine.market_data is None


def test_run_accepts_no_daily_candles_without_session_close_metadata(engine):
    market_data = HistoricalMarketData(
        symbol="EUR/USD",
        start_date="2026-01-01",
        end_date="2026-01-01",
        timeframe_data={
            "15M": [],
            "1H": [],
            "4H": [],
            "1D": [],
        },
    )

    result = engine.run(market_data)

    assert result is engine.result
    assert result.total_candles == 0
