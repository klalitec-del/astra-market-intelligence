from app.backtesting.instruments import (
    InstrumentSpec,
    TradingSession,
)
from app.backtesting.instrument_registry import InstrumentRegistry


# Deriv MT5 Standard trading sessions.
# Times are preserved as supplied by the user.
# Broker server timezone has not yet been verified.

DERIV_TRADING_SESSIONS = (
    TradingSession(
        day="Sunday",
        quote_sessions=(("22:10", "24:00"),),
        trade_sessions=(("22:10", "24:00"),),
    ),
    TradingSession(
        day="Monday",
        quote_sessions=(("00:00", "24:00"),),
        trade_sessions=(
            ("00:00", "21:59"),
            ("22:10", "24:00"),
        ),
    ),
    TradingSession(
        day="Tuesday",
        quote_sessions=(("00:00", "24:00"),),
        trade_sessions=(
            ("00:00", "21:59"),
            ("22:10", "24:00"),
        ),
    ),
    TradingSession(
        day="Wednesday",
        quote_sessions=(("00:00", "24:00"),),
        trade_sessions=(
            ("00:00", "21:59"),
            ("22:10", "24:00"),
        ),
    ),
    TradingSession(
        day="Thursday",
        quote_sessions=(("00:00", "24:00"),),
        trade_sessions=(
            ("00:00", "21:59"),
            ("22:10", "24:00"),
        ),
    ),
    TradingSession(
        day="Friday",
        quote_sessions=(("00:00", "21:55"),),
        trade_sessions=(("00:00", "21:55"),),
    ),
)


# Swap multipliers supplied by the user.
# Wednesday is the triple-swap day.

DERIV_SWAP_MULTIPLIERS = (
    ("Monday", 1),
    ("Tuesday", 1),
    ("Wednesday", 3),
    ("Thursday", 1),
    ("Friday", 1),
)


# Supported order types supplied by the user.

DERIV_ORDER_TYPES = (
    "market",
    "limit",
    "stop",
    "stop_limit",
    "stop_loss",
    "take_profit",
)


def create_deriv_mt5_registry() -> InstrumentRegistry:
    """
    Create an instrument registry using Deriv MT5 Standard
    specifications supplied by the user.

    Tick sizes are provisional and based on displayed
    decimal precision. They require broker verification.

    Trading session times are supplied in the broker's
    displayed time. The server timezone is unconfirmed.
    """

    registry = InstrumentRegistry(
        broker_name="Deriv MT5 Standard"
    )

    instruments = [
        InstrumentSpec(
            symbol="EURUSD",
            asset_class="forex",
            contract_size=100_000,
            tick_size=0.00001,
            price_precision=5,
            min_quantity=0.01,
            max_quantity=50,
            quantity_step=0.01,
            profit_currency="USD",
            margin_currency="EUR",
            volume_limit=100,
            spread_type="floating",
            swap_type="points",
            swap_long=-11.42,
            swap_short=2.66,
            triple_swap_day="Wednesday",
            stops_level=20,
            execution_mode="fill_or_kill",
            gtc_mode="good_till_cancelled",
            order_types=DERIV_ORDER_TYPES,
            swap_multipliers=DERIV_SWAP_MULTIPLIERS,
            trading_sessions=DERIV_TRADING_SESSIONS,
        ),

        InstrumentSpec(
            symbol="GBPUSD",
            asset_class="forex",
            contract_size=100_000,
            tick_size=0.00001,
            price_precision=5,
            min_quantity=0.01,
            max_quantity=50,
            quantity_step=0.01,
            profit_currency="USD",
            margin_currency="GBP",
            volume_limit=100,
            spread_type="floating",
            swap_type="points",
            swap_long=-5.43,
            swap_short=-4.13,
            triple_swap_day="Wednesday",
            stops_level=20,
            execution_mode="fill_or_kill",
            gtc_mode="good_till_cancelled",
            order_types=DERIV_ORDER_TYPES,
            swap_multipliers=DERIV_SWAP_MULTIPLIERS,
            trading_sessions=DERIV_TRADING_SESSIONS,
        ),

        InstrumentSpec(
            symbol="USDJPY",
            asset_class="forex",
            contract_size=100_000,
            tick_size=0.001,
            price_precision=3,
            min_quantity=0.01,
            max_quantity=50,
            quantity_step=0.01,
            profit_currency="JPY",
            margin_currency="USD",
            volume_limit=100,
            spread_type="floating",
            swap_type="points",
            swap_long=9.95,
            swap_short=-21.98,
            triple_swap_day="Wednesday",
            stops_level=20,
            execution_mode="fill_or_kill",
            gtc_mode="good_till_cancelled",
            order_types=DERIV_ORDER_TYPES,
            swap_multipliers=DERIV_SWAP_MULTIPLIERS,
            trading_sessions=DERIV_TRADING_SESSIONS,
        ),

        InstrumentSpec(
            symbol="EURJPY",
            asset_class="forex",
            contract_size=100_000,
            tick_size=0.001,
            price_precision=3,
            min_quantity=0.01,
            max_quantity=20,
            quantity_step=0.01,
            profit_currency="JPY",
            margin_currency="EUR",
            volume_limit=40,
            spread_type="floating",
            swap_type="points",
            swap_long=4.15,
            swap_short=-11.84,
            triple_swap_day="Wednesday",
            stops_level=20,
            execution_mode="fill_or_kill",
            gtc_mode="good_till_cancelled",
            order_types=DERIV_ORDER_TYPES,
            swap_multipliers=DERIV_SWAP_MULTIPLIERS,
            trading_sessions=DERIV_TRADING_SESSIONS,
        ),
    ]

    for instrument in instruments:
        registry.register(instrument)

    return registry