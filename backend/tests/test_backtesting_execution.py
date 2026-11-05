from datetime import datetime, timezone

import pytest

from app.backtesting.execution import (
    create_pending_order,
    check_limit_order_fill,
    open_trade,
    close_trade,
    check_trade_exit,
)
from app.backtesting.instruments import InstrumentSpec
from app.backtesting.models import BacktestConfig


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


@pytest.fixture
def config():
    return BacktestConfig(
        symbol="EUR/USD",
        lot_size=0.05,
        pending_order_expiry_candles=16,
    )


@pytest.fixture
def signal():
    return {
        "signal_found": True,
        "symbol": "EUR/USD",
        "signal_timestamp": datetime(
            2026, 10, 28, 10, 0, tzinfo=timezone.utc
        ),
        "setup": {
            "direction": "BUY",
            "entry_zone": {
                "midpoint": 1.10000,
            },
            "stop_loss": 1.09500,
            "take_profit": 1.11000,
        },
    }


def test_create_buy_pending_order(signal, config, instrument):
    placed_at = datetime(
        2026, 10, 28, 11, 0, tzinfo=timezone.utc
    )

    order = create_pending_order(
        signal,
        config,
        instrument,
        placed_at,
        100,
    )

    assert order.symbol == "EUR/USD"
    assert order.direction == "BUY"
    assert order.entry_price == 1.10000
    assert order.stop_loss == 1.09500
    assert order.take_profit == 1.11000
    assert order.quantity == 0.05
    assert order.expires_at_index == 116
    assert order.status == "pending"


def test_create_sell_pending_order(signal, config, instrument):
    signal["setup"]["direction"] = "SELL"
    signal["setup"]["stop_loss"] = 1.10500
    signal["setup"]["take_profit"] = 1.09000

    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    assert order.direction == "SELL"
    assert order.stop_loss == 1.10500
    assert order.take_profit == 1.09000


def test_reject_signal_without_setup(signal, config, instrument):
    signal["setup"] = None

    with pytest.raises(ValueError):
        create_pending_order(
            signal,
            config,
            instrument,
            datetime.now(timezone.utc),
            10,
        )


def test_reject_invalid_buy_prices(signal, config, instrument):
    signal["setup"]["stop_loss"] = 1.10500

    with pytest.raises(ValueError):
        create_pending_order(
            signal,
            config,
            instrument,
            datetime.now(timezone.utc),
            10,
        )


def test_reject_symbol_mismatch(signal, config, instrument):
    signal["symbol"] = "GBP/USD"

    with pytest.raises(ValueError):
        create_pending_order(
            signal,
            config,
            instrument,
            datetime.now(timezone.utc),
            10,
        )


def test_buy_limit_order_fills_when_ask_reaches_entry(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    candle = {
        "open": 1.10100,
        "high": 1.10200,
        "low": 1.09900,
        "close": 1.10050,
    }

    fill_price = check_limit_order_fill(
        order,
        candle,
        spread_price=0.00020,
    )

    assert fill_price == 1.10000


def test_sell_limit_order_fills_when_bid_reaches_entry(
    signal, config, instrument
):
    signal["setup"]["direction"] = "SELL"
    signal["setup"]["stop_loss"] = 1.10500
    signal["setup"]["take_profit"] = 1.09000

    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    candle = {
        "open": 1.09900,
        "high": 1.10100,
        "low": 1.09800,
        "close": 1.10000,
    }

    fill_price = check_limit_order_fill(
        order,
        candle,
        spread_price=0.00020,
    )

    assert fill_price == 1.10000


def test_buy_limit_order_gets_better_price_on_gap(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    candle = {
        "open": 1.09900,
        "high": 1.10000,
        "low": 1.09800,
        "close": 1.09950,
    }

    fill_price = check_limit_order_fill(
        order,
        candle,
        spread_price=0.00020,
    )

    assert fill_price == pytest.approx(1.09910)


def test_order_does_not_fill_when_price_does_not_reach_entry(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    candle = {
        "open": 1.10200,
        "high": 1.10300,
        "low": 1.10100,
        "close": 1.10250,
    }

    fill_price = check_limit_order_fill(
        order,
        candle,
        spread_price=0.00020,
    )

    assert fill_price is None


def test_open_trade_records_entry_commission(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    trade = open_trade(
        order=order,
        fill_price=1.10000,
        opened_at=datetime.now(timezone.utc),
        instrument=instrument,
        commission_per_lot=3.50,
    )

    assert trade.commission == pytest.approx(0.175)
    assert order.status == "filled"


def test_close_buy_trade_calculates_profit(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    close_trade(
        trade,
        exit_price=1.11000,
        closed_at=datetime.now(timezone.utc),
        instrument=instrument,
        commission_per_lot=0,
    )

    assert trade.gross_profit == pytest.approx(50.0)
    assert trade.net_profit == pytest.approx(50.0)
    assert trade.status == "win"
    assert trade.exit_reason == "manual"


def test_close_sell_trade_calculates_profit(
    signal, config, instrument
):
    signal["setup"]["direction"] = "SELL"
    signal["setup"]["stop_loss"] = 1.10500
    signal["setup"]["take_profit"] = 1.09000

    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    close_trade(
        trade,
        exit_price=1.09000,
        closed_at=datetime.now(timezone.utc),
        instrument=instrument,
    )

    assert trade.gross_profit == pytest.approx(50.0)
    assert trade.status == "win"


def test_close_trade_deducts_both_commissions(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc),
        instrument, commission_per_lot=3.50
    )

    close_trade(
        trade,
        exit_price=1.11000,
        closed_at=datetime.now(timezone.utc),
        instrument=instrument,
        commission_per_lot=3.50,
    )

    assert trade.commission == pytest.approx(0.35)
    assert trade.net_profit == pytest.approx(49.65)


def test_close_trade_applies_currency_conversion(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    close_trade(
        trade,
        exit_price=1.11000,
        closed_at=datetime.now(timezone.utc),
        instrument=instrument,
        conversion_rate=1.5,
    )

    assert trade.gross_profit == pytest.approx(75.0)


def test_cannot_close_already_closed_trade(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    now = datetime.now(timezone.utc)

    close_trade(trade, 1.11000, now, instrument)

    with pytest.raises(ValueError):
        close_trade(trade, 1.11000, now, instrument)


def test_buy_trade_hits_stop_loss(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.09700,
            "high": 1.09800,
            "low": 1.09400,
            "close": 1.09600,
        },
    )

    assert result["exit_reason"] == "stop_loss"
    assert result["exit_price"] == 1.09500


def test_buy_trade_hits_take_profit(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.10800,
            "high": 1.11200,
            "low": 1.10700,
            "close": 1.11000,
        },
    )

    assert result["exit_reason"] == "take_profit"
    assert result["exit_price"] == 1.11000


def test_stop_loss_takes_priority_when_both_levels_are_hit(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.10000,
            "high": 1.11200,
            "low": 1.09400,
            "close": 1.10500,
        },
    )

    assert result["exit_reason"] == "stop_loss"
    assert result["exit_price"] == 1.09500


def test_buy_stop_loss_applies_adverse_slippage(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.10000,
            "high": 1.10100,
            "low": 1.09400,
            "close": 1.09600,
        },
        slippage_price=0.00010,
    )

    assert result["exit_price"] == pytest.approx(1.09490)


def test_trade_does_not_exit_when_neither_level_is_hit(
    signal, config, instrument
):
    order = create_pending_order(
        signal, config, instrument,
        datetime.now(timezone.utc), 10
    )

    trade = open_trade(
        order, 1.10000, datetime.now(timezone.utc), instrument
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.10000,
            "high": 1.10400,
            "low": 1.09700,
            "close": 1.10200,
        },
    )

    assert result is None


@pytest.mark.parametrize(
    "spread",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        -0.0001,
        True,
    ],
)
def test_limit_order_rejects_invalid_spread(
    signal, config, instrument, spread
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    candle = {
        "open": 1.10100,
        "high": 1.10300,
        "low": 1.09900,
    }

    with pytest.raises(ValueError):
        check_limit_order_fill(order, candle, spread)


@pytest.mark.parametrize(
    "price",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        0,
        -1,
        True,
    ],
)
def test_limit_order_rejects_invalid_candle_prices(
    signal, config, instrument, price
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    candle = {
        "open": price,
        "high": 1.10300,
        "low": 1.09900,
    }

    with pytest.raises(ValueError):
        check_limit_order_fill(order, candle)


def test_limit_order_rejects_non_dictionary_candle(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    with pytest.raises(ValueError):
        check_limit_order_fill(order, None)


def test_limit_order_rejects_candle_with_missing_fields(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    with pytest.raises(ValueError):
        check_limit_order_fill(
            order,
            {"open": 1.10000, "high": 1.10300},
        )


def test_sell_stop_loss_applies_adverse_slippage(
    signal, config, instrument
):
    sell_signal = {
        **signal,
        "setup": {
            **signal["setup"],
            "direction": "SELL",
            "entry_zone": {"midpoint": 1.10000},
            "stop_loss": 1.10500,
            "take_profit": 1.09000,
        },
    }

    order = create_pending_order(
        sell_signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    trade = open_trade(
        order,
        1.10000,
        datetime.now(timezone.utc),
        instrument,
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.10000,
            "high": 1.10600,
            "low": 1.09900,
            "close": 1.10400,
        },
        slippage_price=0.00010,
    )

    assert result["exit_reason"] == "stop_loss"
    assert result["exit_price"] == pytest.approx(1.10510)


def test_buy_stop_loss_executes_at_open_when_market_gaps_below(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    trade = open_trade(
        order,
        1.10000,
        datetime.now(timezone.utc),
        instrument,
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.09300,
            "high": 1.09400,
            "low": 1.09200,
            "close": 1.09350,
        },
    )

    assert result["exit_reason"] == "stop_loss"
    assert result["exit_price"] == pytest.approx(1.09300)


def test_sell_stop_loss_executes_at_open_when_market_gaps_above(
    signal, config, instrument
):
    sell_signal = {
        **signal,
        "setup": {
            **signal["setup"],
            "direction": "SELL",
            "entry_zone": {"midpoint": 1.10000},
            "stop_loss": 1.10500,
            "take_profit": 1.09000,
        },
    }

    order = create_pending_order(
        sell_signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    trade = open_trade(
        order,
        1.10000,
        datetime.now(timezone.utc),
        instrument,
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.10700,
            "high": 1.10800,
            "low": 1.10600,
            "close": 1.10750,
        },
    )

    assert result["exit_reason"] == "stop_loss"
    assert result["exit_price"] == pytest.approx(1.10700)


def test_buy_take_profit_executes_at_open_when_market_gaps_above(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    trade = open_trade(
        order,
        1.10000,
        datetime.now(timezone.utc),
        instrument,
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.11300,
            "high": 1.11500,
            "low": 1.11200,
            "close": 1.11400,
        },
    )

    assert result["exit_reason"] == "take_profit"
    assert result["exit_price"] == pytest.approx(1.11300)


def test_sell_take_profit_executes_at_open_when_market_gaps_below(
    signal, config, instrument
):
    sell_signal = {
        **signal,
        "setup": {
            **signal["setup"],
            "direction": "SELL",
            "entry_zone": {"midpoint": 1.10000},
            "stop_loss": 1.10500,
            "take_profit": 1.09000,
        },
    }

    order = create_pending_order(
        sell_signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    trade = open_trade(
        order,
        1.10000,
        datetime.now(timezone.utc),
        instrument,
    )

    result = check_trade_exit(
        trade,
        {
            "open": 1.08700,
            "high": 1.08800,
            "low": 1.08600,
            "close": 1.08750,
        },
    )

    assert result["exit_reason"] == "take_profit"
    assert result["exit_price"] == pytest.approx(1.08700)


def test_foreign_currency_commission_is_converted(
    signal, config, instrument
):
    order = create_pending_order(
        signal,
        config,
        instrument,
        datetime.now(timezone.utc),
        10,
    )

    trade = open_trade(
        order=order,
        fill_price=1.10000,
        opened_at=datetime.now(timezone.utc),
        instrument=instrument,
        commission_per_lot=3.50,
        commission_conversion_rate=2.0,
    )

    assert trade.commission == pytest.approx(0.35)

    close_trade(
        trade=trade,
        exit_price=1.11000,
        closed_at=datetime.now(timezone.utc),
        instrument=instrument,
        commission_per_lot=3.50,
        commission_conversion_rate=3.0,
    )

    assert trade.commission == pytest.approx(0.875)
    assert trade.gross_profit == pytest.approx(50.0)
    assert trade.net_profit == pytest.approx(49.125)