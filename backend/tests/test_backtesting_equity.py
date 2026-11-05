import pytest
from datetime import datetime, timezone

from app.backtesting.equity import calculate_unrealized_profit
from app.backtesting.instruments import InstrumentSpec
from app.backtesting.models import Trade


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
def buy_trade():
    return Trade(
        trade_id="T1",
        order_id="O1",
        symbol="EUR/USD",
        direction="BUY",
        entry_price=1.10000,
        stop_loss=1.09500,
        take_profit=1.11000,
        opened_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        quantity=0.01,
        commission=0.02,
    )


@pytest.fixture
def sell_trade():
    return Trade(
        trade_id="T2",
        order_id="O2",
        symbol="EUR/USD",
        direction="SELL",
        entry_price=1.10000,
        stop_loss=1.10500,
        take_profit=1.09000,
        opened_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        quantity=0.01,
        commission=0.02,
    )


def test_buy_unrealized_profit(buy_trade, instrument):
    profit = calculate_unrealized_profit(
        buy_trade,
        1.10500,
        instrument,
    )

    assert profit == pytest.approx(4.98)


def test_sell_unrealized_profit(sell_trade, instrument):
    profit = calculate_unrealized_profit(
        sell_trade,
        1.09500,
        instrument,
    )

    assert profit == pytest.approx(4.98)


def test_buy_unrealized_profit_accounts_for_spread(
    buy_trade,
    instrument,
):
    profit = calculate_unrealized_profit(
        buy_trade,
        1.10500,
        instrument,
        spread_price=0.00020,
    )

    assert profit == pytest.approx(4.88)


def test_unrealized_profit_accounts_for_exit_commission(
    buy_trade,
    instrument,
):
    profit = calculate_unrealized_profit(
        buy_trade,
        1.10500,
        instrument,
        commission_per_lot=2.0,
    )

    assert profit == pytest.approx(4.96)


def test_unrealized_profit_accounts_for_conversion(
    buy_trade,
    instrument,
):
    profit = calculate_unrealized_profit(
        buy_trade,
        1.10500,
        instrument,
        conversion_rate=2.0,
    )

    assert profit == pytest.approx(9.98)


def test_closed_trade_cannot_be_valued(
    buy_trade,
    instrument,
):
    buy_trade.status = "win"

    with pytest.raises(ValueError):
        calculate_unrealized_profit(
            buy_trade,
            1.10500,
            instrument,
        )


def test_invalid_conversion_rate_is_rejected(
    buy_trade,
    instrument,
):
    with pytest.raises(ValueError):
        calculate_unrealized_profit(
            buy_trade,
            1.10500,
            instrument,
            conversion_rate=0,
        )



def test_calculate_total_unrealized_profit(
    buy_trade,
    sell_trade,
    instrument,
):
    from app.backtesting.equity import (
        calculate_total_unrealized_profit,
    )

    current_prices = {
        "EUR/USD": 1.10500,
    }

    total_profit = calculate_total_unrealized_profit(
        trades=[buy_trade, sell_trade],
        current_prices=current_prices,
        instrument=instrument,
    )

    # BUY: +4.98
    # SELL: -5.02
    assert total_profit == pytest.approx(-0.04)


def test_total_unrealized_profit_ignores_closed_trades(
    buy_trade,
    sell_trade,
    instrument,
):
    from app.backtesting.equity import (
        calculate_total_unrealized_profit,
    )

    sell_trade.status = "win"

    total_profit = calculate_total_unrealized_profit(
        trades=[buy_trade, sell_trade],
        current_prices={"EUR/USD": 1.10500},
        instrument=instrument,
    )

    assert total_profit == pytest.approx(4.98)


def test_total_unrealized_profit_rejects_missing_price(
    buy_trade,
    instrument,
):
    from app.backtesting.equity import (
        calculate_total_unrealized_profit,
    )

    with pytest.raises(ValueError, match="Missing current price"):
        calculate_total_unrealized_profit(
            trades=[buy_trade],
            current_prices={},
            instrument=instrument,
        )
