import math
from datetime import datetime
from uuid import uuid4

from app.backtesting.instruments import InstrumentSpec
from app.backtesting.models import BacktestConfig, PendingOrder, Trade


def close_trade(
    trade: Trade,
    exit_price: float,
    closed_at: datetime,
    instrument: InstrumentSpec,
    commission_per_lot: float = 0.0,
    conversion_rate: float = 1.0,
    exit_reason: str = "manual",
    commission_conversion_rate: float = 1.0,
) -> Trade:
    """Close an open trade and calculate its financial results."""

    if trade.status != "open":
        raise ValueError("Only open trades can be closed.")

    if trade.symbol.upper() != instrument.symbol.upper():
        raise ValueError("Trade symbol does not match instrument.")

    if closed_at.tzinfo is None or closed_at.utcoffset() is None:
        raise ValueError("Closing time must be timezone-aware.")

    if closed_at < trade.opened_at:
        raise ValueError("Closing time cannot precede opening time.")

    if (
        isinstance(commission_per_lot, bool)
        or not isinstance(commission_per_lot, (int, float))
        or not math.isfinite(commission_per_lot)
        or commission_per_lot < 0
    ):
        raise ValueError("Commission must be non-negative.")

    if (
        isinstance(conversion_rate, bool)
        or not isinstance(conversion_rate, (int, float))
        or not math.isfinite(conversion_rate)
        or conversion_rate <= 0
    ):
        raise ValueError("Conversion rate must be positive.")

    if (
        isinstance(commission_conversion_rate, bool)
        or not isinstance(commission_conversion_rate, (int, float))
        or not math.isfinite(commission_conversion_rate)
        or commission_conversion_rate <= 0
    ):
        raise ValueError(
            "Commission conversion rate must be positive."
        )

    if not isinstance(exit_reason, str) or not exit_reason.strip():
        raise ValueError("Exit reason cannot be empty.")

    exit_price = instrument.validate_price(exit_price)

    if trade.direction == "BUY":
        gross_profit = (
            (exit_price - trade.entry_price)
            * instrument.contract_size
            * trade.quantity
        )

    elif trade.direction == "SELL":
        gross_profit = (
            (trade.entry_price - exit_price)
            * instrument.contract_size
            * trade.quantity
        )

    else:
        raise ValueError("Invalid trade direction.")

    # Convert instrument profit currency into account currency.
    gross_profit *= conversion_rate

    # Convert exit commission into account currency.
    exit_commission = (
        commission_per_lot
        * trade.quantity
        * commission_conversion_rate
    )

    trade.commission += exit_commission

    trade.gross_profit = gross_profit

    trade.net_profit = gross_profit - trade.commission

    trade.closed_at = closed_at

    trade.exit_price = exit_price

    trade.exit_reason = exit_reason

    if trade.net_profit > 0:
        trade.status = "win"

    elif trade.net_profit < 0:
        trade.status = "loss"

    else:
        trade.status = "breakeven"

    return trade


def open_trade(
    order: PendingOrder,
    fill_price: float,
    opened_at: datetime,
    instrument: InstrumentSpec,
    commission_per_lot: float = 0.0,
    commission_conversion_rate: float = 1.0,
) -> Trade:
    """Convert a filled pending order into an open trade."""

    if order.status != "pending":
        raise ValueError("Only pending orders can be filled.")

    if (
        isinstance(commission_per_lot, bool)
        or not isinstance(commission_per_lot, (int, float))
        or not math.isfinite(commission_per_lot)
        or commission_per_lot < 0
    ):
        raise ValueError(
            "Commission per lot must be a non-negative number."
        )

    if (
        isinstance(commission_conversion_rate, bool)
        or not isinstance(commission_conversion_rate, (int, float))
        or not math.isfinite(commission_conversion_rate)
        or commission_conversion_rate <= 0
    ):
        raise ValueError(
            "Commission conversion rate must be positive."
        )

    fill_price = instrument.validate_price(fill_price)

    if opened_at.tzinfo is None or opened_at.utcoffset() is None:
        raise ValueError("Opening time must be timezone-aware.")

    if order.symbol.upper() != instrument.symbol.upper():
        raise ValueError("Order symbol does not match instrument.")

    if order.direction == "BUY":
        if not order.stop_loss < fill_price < order.take_profit:
            raise ValueError("Invalid BUY trade prices.")

    elif order.direction == "SELL":
        if not order.take_profit < fill_price < order.stop_loss:
            raise ValueError("Invalid SELL trade prices.")

    else:
        raise ValueError("Invalid trade direction.")

    # Convert entry commission into account currency.
    entry_commission = (
        commission_per_lot
        * order.quantity
        * commission_conversion_rate
    )

    trade = Trade(
        trade_id=str(uuid4()),
        order_id=order.order_id,
        symbol=order.symbol,
        direction=order.direction,
        entry_price=fill_price,
        stop_loss=order.stop_loss,
        take_profit=order.take_profit,
        opened_at=opened_at,
        quantity=order.quantity,
        commission=entry_commission,
    )

    order.status = "filled"

    return trade


def create_pending_order(
    signal: dict,
    config: BacktestConfig,
    instrument: InstrumentSpec,
    placed_at: datetime,
    current_candle_index: int,
) -> PendingOrder:
    """
    Create a pending limit order from a valid strategy signal.

    The order uses the midpoint of the strategy's entry zone.
    """

    if not signal.get("signal_found"):
        raise ValueError("Cannot create an order without a valid signal.")

    if signal.get("symbol", "").upper() != instrument.symbol.upper():
        raise ValueError("Signal symbol does not match instrument.")

    setup = signal.get("setup")

    if not isinstance(setup, dict):
        raise ValueError("Signal does not contain a valid setup.")

    direction = setup.get("direction")

    if direction not in {"BUY", "SELL"}:
        raise ValueError("Invalid trade direction.")

    entry_zone = setup.get("entry_zone")

    if not isinstance(entry_zone, dict):
        raise ValueError("Invalid entry zone.")

    entry_price = instrument.validate_price(
        entry_zone.get("midpoint")
    )

    stop_loss = instrument.validate_price(
        setup.get("stop_loss")
    )

    take_profit = instrument.validate_price(
        setup.get("take_profit")
    )

    if direction == "BUY":
        if not stop_loss < entry_price < take_profit:
            raise ValueError("Invalid BUY order price arrangement.")

    else:
        if not take_profit < entry_price < stop_loss:
            raise ValueError("Invalid SELL order price arrangement.")

    if (
        isinstance(current_candle_index, bool)
        or not isinstance(current_candle_index, int)
        or current_candle_index < 0
    ):
        raise ValueError("Candle index must be a non-negative integer.")

    if placed_at.tzinfo is None or placed_at.utcoffset() is None:
        raise ValueError("Order placement time must be timezone-aware.")

    quantity = instrument.normalize_quantity(config.lot_size)

    expires_at_index = (
        current_candle_index
        + config.pending_order_expiry_candles
    )

    return PendingOrder(
        order_id=str(uuid4()),
        symbol=instrument.symbol,
        direction=direction,
        entry_price=entry_price,
        stop_loss=stop_loss,
        take_profit=take_profit,
        quantity=quantity,
        placed_at=placed_at,
        expires_at_index=expires_at_index,
        signal_timestamp=signal["signal_timestamp"],
    )


def check_limit_order_fill(
    order: PendingOrder,
    candle: dict,
    spread_price: float = 0.0,
) -> float | None:
    """
    Check whether a pending limit order is filled by a candle.

    Returns:
        Fill price if triggered, otherwise None.

    BUY orders execute against Ask.
    SELL orders execute against Bid.
    """

    if order.status != "pending":
        return None

    # Validate spread.
    if (
        isinstance(spread_price, bool)
        or not isinstance(spread_price, (int, float))
        or not math.isfinite(spread_price)
        or spread_price < 0
    ):
        raise ValueError("Spread must be a finite, non-negative number.")

    # Validate candle structure.
    if not isinstance(candle, dict):
        raise ValueError("Candle must be a dictionary.")

    required_fields = {"open", "high", "low"}

    if not required_fields.issubset(candle):
        raise ValueError("Candle is missing required price fields.")

    open_price = candle["open"]
    high_price = candle["high"]
    low_price = candle["low"]

    prices = (open_price, high_price, low_price)

    # Validate candle prices.
    if any(
        isinstance(price, bool)
        or not isinstance(price, (int, float))
        or not math.isfinite(price)
        or price <= 0
        for price in prices
    ):
        raise ValueError(
            "Candle prices must be finite positive numbers."
        )

    # Validate OHLC relationships.
    if high_price < max(open_price, low_price):
        raise ValueError("Invalid candle high price.")

    if low_price > min(low_price, high_price):
        raise ValueError("Invalid candle low price.")

    half_spread = spread_price / 2

    if order.direction == "BUY":
        ask_open = open_price + half_spread
        ask_low = low_price + half_spread

        if ask_open <= order.entry_price:
            return ask_open

        if ask_low <= order.entry_price:
            return order.entry_price

    elif order.direction == "SELL":
        bid_open = open_price - half_spread
        bid_high = high_price - half_spread

        if bid_open >= order.entry_price:
            return bid_open

        if bid_high >= order.entry_price:
            return order.entry_price

    else:
        raise ValueError("Invalid order direction.")

    return None


def check_trade_exit(
    trade: Trade,
    candle: dict,
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
) -> dict | None:
    """
    Check whether an open trade hits its stop-loss or take-profit.

    Returns:
        A dictionary containing exit_price and exit_reason,
        or None if neither exit level was reached.
    """

    if trade.status != "open":
        return None

    for name, value in {
        "spread_price": spread_price,
        "slippage_price": slippage_price,
    }.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(
                f"{name} must be a non-negative number."
            )

    required_fields = {"open", "high", "low", "close"}

    if not isinstance(candle, dict):
        raise ValueError("Candle must be a dictionary.")

    if not required_fields.issubset(candle):
        raise ValueError("Candle is missing required price fields.")

    prices = [
        candle["open"],
        candle["high"],
        candle["low"],
        candle["close"],
    ]

    for price in prices:
        if (
            isinstance(price, bool)
            or not isinstance(price, (int, float))
            or not math.isfinite(price)
            or price <= 0
        ):
            raise ValueError("Candle prices must be positive numbers.")

    open_price = candle["open"]
    high_price = candle["high"]
    low_price = candle["low"]

    if (
        high_price < max(open_price, low_price, candle["close"])
        or low_price > min(open_price, high_price, candle["close"])
    ):
        raise ValueError("Invalid candle OHLC prices.")

    half_spread = spread_price / 2

    if trade.direction == "BUY":

        bid_open = open_price - half_spread
        bid_high = high_price - half_spread
        bid_low = low_price - half_spread

        # Stop-loss takes priority over take-profit.
        if bid_open <= trade.stop_loss:
            return {
                "exit_price": bid_open - slippage_price,
                "exit_reason": "stop_loss",
            }

        if bid_low <= trade.stop_loss:
            return {
                "exit_price": trade.stop_loss - slippage_price,
                "exit_reason": "stop_loss",
            }

        if bid_open >= trade.take_profit:
            return {
                "exit_price": bid_open,
                "exit_reason": "take_profit",
            }

        if bid_high >= trade.take_profit:
            return {
                "exit_price": trade.take_profit,
                "exit_reason": "take_profit",
            }

    elif trade.direction == "SELL":

        ask_open = open_price + half_spread
        ask_high = high_price + half_spread
        ask_low = low_price + half_spread

        # Stop-loss takes priority over take-profit.
        if ask_open >= trade.stop_loss:
            return {
                "exit_price": ask_open + slippage_price,
                "exit_reason": "stop_loss",
            }

        if ask_high >= trade.stop_loss:
            return {
                "exit_price": trade.stop_loss + slippage_price,
                "exit_reason": "stop_loss",
            }

        if ask_open <= trade.take_profit:
            return {
                "exit_price": ask_open,
                "exit_reason": "take_profit",
            }

        if ask_low <= trade.take_profit:
            return {
                "exit_price": trade.take_profit,
                "exit_reason": "take_profit",
            }

    else:
        raise ValueError("Invalid trade direction.")

    return None