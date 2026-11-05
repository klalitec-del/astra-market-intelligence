import pytest
from datetime import datetime, timezone

from app.backtesting.metrics import (
    calculate_metrics,
    calculate_equity_drawdown,
)
from app.backtesting.models import Trade, EquitySnapshot


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def make_trade(
    net_profit,
    opened_at=None,
    closed_at=None,
):
    if net_profit > 0:
        status = "win"
    elif net_profit < 0:
        status = "loss"
    else:
        status = "breakeven"

    return Trade(
        trade_id=f"trade-{net_profit}",
        order_id=f"order-{net_profit}",
        symbol="EURUSD",
        direction="buy",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        opened_at=opened_at or datetime(
            2026, 1, 1, tzinfo=timezone.utc
        ),
        quantity=0.1,
        status=status,
        closed_at=closed_at or datetime(
            2026, 1, 1, 1, tzinfo=timezone.utc
        ),
        exit_price=1.1050,
        gross_profit=net_profit,
        commission=0.0,
        net_profit=net_profit,
    )


# --------------------------------------------------
# Completed trade metrics
# --------------------------------------------------

def test_calculate_metrics_with_no_trades():
    metrics = calculate_metrics(
        trades=[],
        initial_balance=10000,
    )

    assert metrics["total_trades"] == 0
    assert metrics["open_trades"] == 0
    assert metrics["winning_trades"] == 0
    assert metrics["losing_trades"] == 0
    assert metrics["breakeven_trades"] == 0
    assert metrics["win_rate"] == 0
    assert metrics["net_profit"] == 0


def test_calculate_metrics_with_winning_trades():
    trades = [
        make_trade(100),
        make_trade(200),
        make_trade(-50),
    ]

    metrics = calculate_metrics(
        trades=trades,
        initial_balance=10000,
    )

    assert metrics["total_trades"] == 3
    assert metrics["winning_trades"] == 2
    assert metrics["losing_trades"] == 1
    assert metrics["net_profit"] == 250
    assert metrics["win_rate"] == pytest.approx(66.6667)
    assert metrics["loss_rate"] == pytest.approx(33.3333, abs=0.001)


def test_calculate_metrics_with_only_winning_trades():
    trades = [
        make_trade(100),
        make_trade(200),
    ]

    metrics = calculate_metrics(
        trades=trades,
        initial_balance=10000,
    )

    assert metrics["total_trades"] == 2
    assert metrics["winning_trades"] == 2
    assert metrics["losing_trades"] == 0
    assert metrics["win_rate"] == 100


def test_calculate_metrics_with_only_losing_trades():
    trades = [
        make_trade(-100),
        make_trade(-200),
    ]

    metrics = calculate_metrics(
        trades=trades,
        initial_balance=10000,
    )

    assert metrics["total_trades"] == 2
    assert metrics["winning_trades"] == 0
    assert metrics["losing_trades"] == 2
    assert metrics["win_rate"] == 0


def test_calculate_metrics_with_breakeven_trade():
    trades = [
        make_trade(0),
    ]

    metrics = calculate_metrics(
        trades=trades,
        initial_balance=10000,
    )

    assert metrics["total_trades"] == 1
    assert metrics["breakeven_trades"] == 1
    assert metrics["winning_trades"] == 0
    assert metrics["losing_trades"] == 0


def test_calculate_metrics_average_win_and_loss():
    trades = [
        make_trade(100),
        make_trade(200),
        make_trade(-50),
        make_trade(-150),
    ]

    metrics = calculate_metrics(
        trades=trades,
        initial_balance=10000,
    )

    assert metrics["average_win"] == 150
    assert metrics["average_loss"] == 100


def test_calculate_metrics_profit_factor():
    trades = [
        make_trade(300),
        make_trade(200),
        make_trade(-100),
    ]

    metrics = calculate_metrics(
        trades=trades,
        initial_balance=10000,
    )

    assert metrics["profit_factor"] == 5


def test_calculate_metrics_with_no_losses():
    trades = [
        make_trade(100),
        make_trade(200),
    ]

    metrics = calculate_metrics(
        trades=trades,
        initial_balance=10000,
    )

    assert metrics["profit_factor"] is None


def test_calculate_metrics_with_no_wins():
    trades = [
        make_trade(-100),
        make_trade(-200),
    ]

    metrics = calculate_metrics(
        trades=trades,
        initial_balance=10000,
    )

    assert metrics["profit_factor"] == 0


def test_calculate_metrics_excludes_open_trades():
    open_trade = Trade(
        trade_id="trade-open",
        order_id="order-open",
        symbol="EURUSD",
        direction="buy",
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100,
        opened_at=datetime(
            2026, 1, 1, tzinfo=timezone.utc
        ),
        quantity=0.1,
        status="open",
        gross_profit=50,
        net_profit=50,
    )

    completed_trade = make_trade(100)

    metrics = calculate_metrics(
        trades=[open_trade, completed_trade],
        initial_balance=10000,
    )

    assert metrics["total_trades"] == 1
    assert metrics["open_trades"] == 1
    assert metrics["winning_trades"] == 1
    assert metrics["net_profit"] == 100


# --------------------------------------------------
# Equity drawdown tests
# --------------------------------------------------

def test_equity_drawdown_with_no_drawdown():
    equity_curve = [
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 1, tzinfo=timezone.utc
            ),
            balance=10100,
            unrealized_profit=0,
            equity=10100,
        ),
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 2, tzinfo=timezone.utc
            ),
            balance=10200,
            unrealized_profit=0,
            equity=10200,
        ),
    ]

    metrics = calculate_equity_drawdown(
        equity_curve=equity_curve,
        initial_balance=10000,
    )

    assert metrics["max_equity"] == 10200
    assert metrics["max_equity_drawdown"] == 0
    assert metrics["max_equity_drawdown_percentage"] == 0
    assert metrics["current_drawdown"] == 0
    assert metrics["current_drawdown_percentage"] == 0
    assert metrics["max_drawdown_duration"] == 0


def test_equity_drawdown_with_floating_loss():
    equity_curve = [
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 1, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=-500,
            equity=9500,
        ),
    ]

    metrics = calculate_equity_drawdown(
        equity_curve=equity_curve,
        initial_balance=10000,
    )

    assert metrics["max_equity_drawdown"] == 500
    assert metrics["max_equity_drawdown_percentage"] == 5
    assert metrics["current_drawdown"] == 500
    assert metrics["current_drawdown_percentage"] == 5


def test_equity_drawdown_with_recovery():
    equity_curve = [
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 1, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=-500,
            equity=9500,
        ),
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 2, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=0,
            equity=10000,
        ),
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 3, tzinfo=timezone.utc
            ),
            balance=10300,
            unrealized_profit=0,
            equity=10300,
        ),
    ]

    metrics = calculate_equity_drawdown(
        equity_curve=equity_curve,
        initial_balance=10000,
    )

    assert metrics["max_equity_drawdown"] == 500
    assert metrics["current_drawdown"] == 0
    assert metrics["current_drawdown_percentage"] == 0


def test_equity_drawdown_duration():
    equity_curve = [
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 1, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=0,
            equity=10000,
        ),
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 2, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=-500,
            equity=9500,
        ),
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 3, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=-300,
            equity=9700,
        ),
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 4, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=-200,
            equity=9800,
        ),
    ]

    metrics = calculate_equity_drawdown(
        equity_curve=equity_curve,
        initial_balance=10000,
    )

    assert metrics["max_drawdown_duration"] == 7200


def test_equity_drawdown_with_empty_curve():
    metrics = calculate_equity_drawdown(
        equity_curve=[],
        initial_balance=10000,
    )

    assert metrics["max_equity"] == 10000
    assert metrics["max_equity_drawdown"] == 0
    assert metrics["max_equity_drawdown_percentage"] == 0
    assert metrics["current_drawdown"] == 0
    assert metrics["current_drawdown_percentage"] == 0
    assert metrics["max_drawdown_duration"] == 0


def test_equity_drawdown_ends_when_equity_returns_to_previous_peak():
    equity_curve = [
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 1, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=0,
            equity=10000,
        ),
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 2, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=-500,
            equity=9500,
        ),
        EquitySnapshot(
            timestamp=datetime(
                2026, 1, 1, 3, tzinfo=timezone.utc
            ),
            balance=10000,
            unrealized_profit=0,
            equity=10000,
        ),
    ]

    metrics = calculate_equity_drawdown(
        equity_curve=equity_curve,
        initial_balance=10000,
    )

    assert metrics["max_equity_drawdown"] == 500
    assert metrics["current_drawdown"] == 0
    assert metrics["current_drawdown_percentage"] == 0
    assert metrics["max_drawdown_duration"] == 3600


# --------------------------------------------------
# Validation tests
# --------------------------------------------------

def test_equity_drawdown_rejects_non_list_curve():
    with pytest.raises(TypeError):
        calculate_equity_drawdown(
            equity_curve="invalid",
            initial_balance=10000,
        )


def test_equity_drawdown_rejects_invalid_snapshot():
    with pytest.raises(TypeError):
        calculate_equity_drawdown(
            equity_curve=["invalid"],
            initial_balance=10000,
        )


@pytest.mark.parametrize(
    "initial_balance",
    [float("nan"), float("inf"), float("-inf")],
)
def test_equity_drawdown_rejects_non_finite_initial_balance(
    initial_balance,
):
    with pytest.raises(ValueError):
        calculate_equity_drawdown(
            equity_curve=[],
            initial_balance=initial_balance,
        )


@pytest.mark.parametrize(
    "equity",
    [float("nan"), float("inf"), float("-inf")],
)
def test_equity_drawdown_rejects_non_finite_equity(equity):
    snapshot = EquitySnapshot(
        timestamp=datetime(
            2026, 1, 1, 1, tzinfo=timezone.utc
        ),
        balance=10000,
        unrealized_profit=0,
        equity=equity,
    )

    with pytest.raises(ValueError):
        calculate_equity_drawdown(
            equity_curve=[snapshot],
            initial_balance=10000,
        )


def test_equity_drawdown_rejects_inconsistent_equity():
    snapshot = EquitySnapshot(
        timestamp=datetime(
            2026, 1, 1, 1, tzinfo=timezone.utc
        ),
        balance=10000,
        unrealized_profit=-500,
        equity=9800,
    )

    with pytest.raises(ValueError):
        calculate_equity_drawdown(
            equity_curve=[snapshot],
            initial_balance=10000,
        )


def test_equity_drawdown_rejects_naive_timestamp():
    snapshot = EquitySnapshot(
        timestamp=datetime(2026, 1, 1, 1),
        balance=10000,
        unrealized_profit=0,
        equity=10000,
    )

    with pytest.raises(ValueError):
        calculate_equity_drawdown(
            equity_curve=[snapshot],
            initial_balance=10000,
        )
