import math

from app.backtesting.instruments import InstrumentSpec
from app.backtesting.models import Trade


def calculate_unrealized_profit(
    trade: Trade,
    current_price: float,
    instrument: InstrumentSpec,
    spread_price: float = 0.0,
    commission_per_lot: float = 0.0,
    conversion_rate: float = 1.0,
    commission_conversion_rate: float = 1.0,
) -> float:
    """
    Calculate the unrealized net profit of an open trade.

    BUY positions are valued at Bid.
    SELL positions are valued at Ask.

    The result includes the entry commission and an
    estimated exit commission.

    Profit conversion and commission conversion are handled
    separately because they may use different currencies.
    """

    if not isinstance(trade, Trade):
        raise TypeError("trade must be a Trade instance.")

    if trade.status != "open":
        raise ValueError("Only open trades can be valued.")

    if not isinstance(instrument, InstrumentSpec):
        raise TypeError(
            "instrument must be an InstrumentSpec instance."
        )

    if trade.symbol.upper() != instrument.symbol.upper():
        raise ValueError("Trade symbol does not match instrument.")

    for name, value in {
        "current_price": current_price,
        "spread_price": spread_price,
        "conversion_rate": conversion_rate,
        "commission_per_lot": commission_per_lot,
        "commission_conversion_rate": commission_conversion_rate,
    }.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name} must be a finite number.")

    if current_price <= 0:
        raise ValueError("Current price must be positive.")

    if spread_price < 0:
        raise ValueError("Spread cannot be negative.")

    if conversion_rate <= 0:
        raise ValueError("Conversion rate must be positive.")

    if commission_per_lot < 0:
        raise ValueError(
            "commission_per_lot must be non-negative."
        )

    if commission_conversion_rate <= 0:
        raise ValueError(
            "Commission conversion rate must be positive."
        )

    half_spread = spread_price / 2

    if trade.direction == "BUY":
        exit_price = current_price - half_spread

        gross_profit = (
            (exit_price - trade.entry_price)
            * instrument.contract_size
            * trade.quantity
        )

    elif trade.direction == "SELL":
        exit_price = current_price + half_spread

        gross_profit = (
            (trade.entry_price - exit_price)
            * instrument.contract_size
            * trade.quantity
        )

    else:
        raise ValueError("Invalid trade direction.")

    # Convert instrument profit currency into account currency.
    gross_profit *= conversion_rate

    # Convert estimated exit commission into account currency.
    estimated_exit_commission = (
        commission_per_lot
        * trade.quantity
        * commission_conversion_rate
    )

    return (
        gross_profit
        - trade.commission
        - estimated_exit_commission
    )


def calculate_total_unrealized_profit(
    trades: list[Trade],
    current_prices: dict[str, float],
    instrument: InstrumentSpec,
    spread_price: float = 0.0,
    commission_per_lot: float = 0.0,
    conversion_rate: float = 1.0,
    commission_conversion_rate: float = 1.0,
) -> float:
    """
    Calculate the combined unrealized profit of open trades.
    """

    total_profit = 0.0

    for trade in trades:
        if trade.status != "open":
            continue

        if trade.symbol not in current_prices:
            raise ValueError(
                f"Missing current price for {trade.symbol}."
            )

        total_profit += calculate_unrealized_profit(
            trade=trade,
            current_price=current_prices[trade.symbol],
            instrument=instrument,
            spread_price=spread_price,
            commission_per_lot=commission_per_lot,
            conversion_rate=conversion_rate,
            commission_conversion_rate=commission_conversion_rate,
        )

    return total_profit