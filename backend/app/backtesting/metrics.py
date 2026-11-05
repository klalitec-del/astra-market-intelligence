import math
from datetime import datetime

from app.backtesting.models import Trade, EquitySnapshot


def calculate_equity_drawdown(
    equity_curve: list[EquitySnapshot],
    initial_balance: float,
) -> dict:
    """
    Calculate drawdown metrics using account equity snapshots.

    The initial balance is treated as the starting equity peak.
    """

    if not isinstance(equity_curve, list):
        raise TypeError("equity_curve must be a list.")

    if (
        isinstance(initial_balance, bool)
        or not isinstance(initial_balance, (int, float))
        or not math.isfinite(initial_balance)
        or initial_balance <= 0
    ):
        raise ValueError(
            "initial_balance must be a positive finite number."
        )

    if not all(
        isinstance(snapshot, EquitySnapshot)
        for snapshot in equity_curve
    ):
        raise TypeError(
            "Every item in equity_curve must be an EquitySnapshot."
        )

    # Validate every equity snapshot.
    for snapshot in equity_curve:

        if (
            not isinstance(snapshot.timestamp, datetime)
            or snapshot.timestamp.tzinfo is None
            or snapshot.timestamp.utcoffset() is None
        ):
            raise ValueError(
                "Every snapshot must have a timezone-aware datetime."
            )

        for field_name in (
            "balance",
            "unrealized_profit",
            "equity",
        ):
            value = getattr(snapshot, field_name)

            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(
                    f"Snapshot {field_name} must be a finite number."
                )

        # Verify that equity is correctly calculated.
        expected_equity = (
            snapshot.balance + snapshot.unrealized_profit
        )

        if not math.isclose(
            snapshot.equity,
            expected_equity,
            rel_tol=1e-9,
            abs_tol=1e-6,
        ):
            raise ValueError(
                "Snapshot equity must equal "
                "balance + unrealized_profit."
            )

    if not equity_curve:
        return {
            "max_equity": float(initial_balance),
            "max_equity_drawdown": 0.0,
            "max_equity_drawdown_percentage": 0.0,
            "current_drawdown": 0.0,
            "current_drawdown_percentage": 0.0,
            "max_drawdown_duration": 0.0,
        }

    # Sort snapshots chronologically.
    ordered_snapshots = sorted(
        equity_curve,
        key=lambda snapshot: snapshot.timestamp,
    )

    peak_equity = float(initial_balance)
    max_equity = peak_equity

    max_drawdown = 0.0
    max_drawdown_percentage = 0.0

    current_drawdown = 0.0
    current_drawdown_percentage = 0.0

    drawdown_start = None
    max_drawdown_duration = 0.0

    for snapshot in ordered_snapshots:

        equity = snapshot.equity

        # Handle recovery to or above the previous peak.
        if equity >= peak_equity:

            if drawdown_start is not None:
                duration = (
                    snapshot.timestamp - drawdown_start
                ).total_seconds()

                max_drawdown_duration = max(
                    max_drawdown_duration,
                    duration,
                )

                drawdown_start = None

            peak_equity = equity
            max_equity = max(max_equity, equity)

        # Calculate current drawdown.
        drawdown = peak_equity - equity

        drawdown_percentage = (
            drawdown / peak_equity * 100
            if peak_equity > 0 else 0.0
        )

        if drawdown > 0 and drawdown_start is None:
            drawdown_start = snapshot.timestamp

        max_drawdown = max(
            max_drawdown,
            drawdown,
        )

        max_drawdown_percentage = max(
            max_drawdown_percentage,
            drawdown_percentage,
        )

        current_drawdown = drawdown
        current_drawdown_percentage = drawdown_percentage

    # Account for a drawdown that has not recovered.
    if drawdown_start is not None:
        duration = (
            ordered_snapshots[-1].timestamp - drawdown_start
        ).total_seconds()

        max_drawdown_duration = max(
            max_drawdown_duration,
            duration,
        )

    return {
        "max_equity": max_equity,
        "max_equity_drawdown": max_drawdown,
        "max_equity_drawdown_percentage": max_drawdown_percentage,
        "current_drawdown": current_drawdown,
        "current_drawdown_percentage": current_drawdown_percentage,
        "max_drawdown_duration": max_drawdown_duration,
    }


def calculate_metrics(
    trades: list[Trade],
    initial_balance: float,
    equity_curve: list[EquitySnapshot] | None = None,
) -> dict:
    """
    Calculate performance metrics from completed backtest trades.

    Open trades are excluded from realized performance calculations.
    Equity-based drawdown uses account equity snapshots.
    """

    if not isinstance(trades, list):
        raise TypeError("trades must be a list.")

    if (
        isinstance(initial_balance, bool)
        or not isinstance(initial_balance, (int, float))
        or not math.isfinite(initial_balance)
        or initial_balance <= 0
    ):
        raise ValueError(
            "initial_balance must be a positive finite number."
        )

    if not all(isinstance(trade, Trade) for trade in trades):
        raise TypeError("Every item in trades must be a Trade.")

    # Separate completed and open trades.
    completed_trades = [
        trade for trade in trades
        if trade.status in {"win", "loss", "breakeven"}
    ]

    open_trades = [
        trade for trade in trades
        if trade.status == "open"
    ]

    total_trades = len(completed_trades)

    winning_trades = [
        trade for trade in completed_trades
        if trade.status == "win"
    ]

    losing_trades = [
        trade for trade in completed_trades
        if trade.status == "loss"
    ]

    breakeven_trades = [
        trade for trade in completed_trades
        if trade.status == "breakeven"
    ]

    total_wins = len(winning_trades)
    total_losses = len(losing_trades)
    total_breakeven = len(breakeven_trades)

    # Calculate gross profit and gross loss.
    gross_profit = sum(
        trade.gross_profit
        for trade in completed_trades
        if trade.gross_profit > 0
    )

    gross_loss = abs(sum(
        trade.gross_profit
        for trade in completed_trades
        if trade.gross_profit < 0
    ))

    # Calculate total realized net profit.
    net_profit = sum(
        trade.net_profit
        for trade in completed_trades
    )

    # Calculate win and loss rates.
    win_rate = (
        total_wins / total_trades * 100
        if total_trades else 0.0
    )

    loss_rate = (
        total_losses / total_trades * 100
        if total_trades else 0.0
    )

    # Calculate profit factor.
    profit_factor = (
        gross_profit / gross_loss
        if gross_loss > 0
        else None
    )

    # Calculate average winning and losing trades.
    average_win = (
        sum(trade.net_profit for trade in winning_trades)
        / total_wins
        if total_wins else 0.0
    )

    average_loss = (
        abs(sum(trade.net_profit for trade in losing_trades))
        / total_losses
        if total_losses else 0.0
    )

    # Calculate account return.
    return_percentage = (
        net_profit / initial_balance * 100
    )

    # Calculate maximum drawdown using realized balance.
    ordered_trades = sorted(
        completed_trades,
        key=lambda trade: trade.closed_at,
    )

    current_balance = float(initial_balance)
    peak_balance = current_balance

    max_drawdown = 0.0
    max_drawdown_percentage = 0.0

    for trade in ordered_trades:
        current_balance += trade.net_profit

        peak_balance = max(
            peak_balance,
            current_balance,
        )

        drawdown = peak_balance - current_balance

        drawdown_percentage = (
            drawdown / peak_balance * 100
            if peak_balance > 0 else 0.0
        )

        max_drawdown = max(
            max_drawdown,
            drawdown,
        )

        max_drawdown_percentage = max(
            max_drawdown_percentage,
            drawdown_percentage,
        )

    # Calculate equity-based drawdown.
    equity_metrics = calculate_equity_drawdown(
        equity_curve=(
            equity_curve if equity_curve is not None else []
        ),
        initial_balance=initial_balance,
    )

    return {
        "total_trades": total_trades,
        "open_trades": len(open_trades),
        "winning_trades": total_wins,
        "losing_trades": total_losses,
        "breakeven_trades": total_breakeven,
        "win_rate": win_rate,
        "loss_rate": loss_rate,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "net_profit": net_profit,
        "profit_factor": profit_factor,
        "average_win": average_win,
        "average_loss": average_loss,
        "return_percentage": return_percentage,
        "max_drawdown": max_drawdown,
        "max_drawdown_percentage": max_drawdown_percentage,
        **equity_metrics,
    }