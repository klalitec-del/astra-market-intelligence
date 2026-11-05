import math
import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from typing import Literal


AssetClass = Literal[
    "forex",
    "commodity",
    "index",
    "stock",
    "cryptocurrency",
]

Weekday = Literal[
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

OrderType = Literal[
    "market",
    "limit",
    "stop",
    "stop_limit",
    "stop_loss",
    "take_profit",
]


@dataclass(frozen=True)
class TradingSession:
    """Broker trading and quotation hours for one weekday."""

    day: Weekday

    quote_sessions: tuple[tuple[str, str], ...] = ()
    trade_sessions: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        valid_days = {
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        }

        if self.day not in valid_days:
            raise ValueError("Invalid trading session day.")

        for session_type, sessions in (
            ("quote", self.quote_sessions),
            ("trade", self.trade_sessions),
        ):
            if not isinstance(sessions, tuple):
                raise ValueError(
                    f"{session_type.capitalize()} sessions must be a tuple."
                )

            for session in sessions:
                if not isinstance(session, tuple) or len(session) != 2:
                    raise ValueError(
                        f"Each {session_type} session must contain "
                        "a start and end time."
                    )

                start, end = session

                start_minutes = self._time_to_minutes(start)
                end_minutes = self._time_to_minutes(end)

                if start_minutes >= end_minutes:
                    raise ValueError(
                        f"{session_type.capitalize()} session start "
                        "must be before its end."
                    )

    @staticmethod
    def _time_to_minutes(value: str) -> int:
        """Convert a valid HH:MM time into minutes after midnight."""

        if not isinstance(value, str):
            raise ValueError("Session times must be strings.")

        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d|24:00", value):
            raise ValueError(
                "Session times must use valid HH:MM format."
            )

        if value == "24:00":
            return 1440

        hour, minute = map(int, value.split(":"))

        return hour * 60 + minute


@dataclass(frozen=True)
class InstrumentSpec:
    """Trading specifications for a financial instrument."""

    symbol: str
    asset_class: AssetClass

    contract_size: float

    tick_size: float
    price_precision: int

    min_quantity: float
    max_quantity: float
    quantity_step: float

    profit_currency: str

    tick_value: float | None = None

    # Broker-specific specifications
    margin_currency: str | None = None

    volume_limit: float | None = None

    spread_type: Literal["fixed", "floating"] | None = None

    swap_type: Literal["points", "currency", "percentage"] | None = None

    swap_long: float | None = None

    swap_short: float | None = None

    triple_swap_day: Weekday | None = None

    # Additional broker trading constraints
    stops_level: int | None = None

    execution_mode: Literal["fill_or_kill"] | None = None

    gtc_mode: Literal["good_till_cancelled"] | None = None

    order_types: tuple[OrderType, ...] = ()

    swap_multipliers: tuple[tuple[str, float], ...] = ()

    trading_sessions: tuple[TradingSession, ...] = ()

    def __post_init__(self):
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("Symbol cannot be empty.")

        if self.asset_class not in {
            "forex",
            "commodity",
            "index",
            "stock",
            "cryptocurrency",
        }:
            raise ValueError("Unsupported asset class.")

        positive_fields = {
            "contract_size": self.contract_size,
            "tick_size": self.tick_size,
            "min_quantity": self.min_quantity,
            "max_quantity": self.max_quantity,
            "quantity_step": self.quantity_step,
        }

        for name, value in positive_fields.items():
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value <= 0
            ):
                raise ValueError(
                    f"{name} must be a positive finite number."
                )

        if self.max_quantity < self.min_quantity:
            raise ValueError(
                "Maximum quantity cannot be below minimum quantity."
            )

        if (
            isinstance(self.price_precision, bool)
            or not isinstance(self.price_precision, int)
            or self.price_precision < 0
        ):
            raise ValueError(
                "Price precision must be a non-negative integer."
            )

        if (
            not isinstance(self.profit_currency, str)
            or len(self.profit_currency.strip()) != 3
        ):
            raise ValueError(
                "Profit currency must be a three-letter currency code."
            )

        if self.margin_currency is not None:
            if (
                not isinstance(self.margin_currency, str)
                or len(self.margin_currency.strip()) != 3
            ):
                raise ValueError(
                    "Margin currency must be a three-letter currency code."
                )

        if self.volume_limit is not None:
            if (
                isinstance(self.volume_limit, bool)
                or not isinstance(self.volume_limit, (int, float))
                or not math.isfinite(self.volume_limit)
                or self.volume_limit <= 0
            ):
                raise ValueError(
                    "Volume limit must be a positive finite number."
                )

            if self.volume_limit < self.min_quantity:
                raise ValueError(
                    "Volume limit cannot be below minimum quantity."
                )

        if self.spread_type not in {None, "fixed", "floating"}:
            raise ValueError("Invalid spread type.")

        if self.swap_type not in {
            None,
            "points",
            "currency",
            "percentage",
        }:
            raise ValueError("Invalid swap type.")

        valid_days = {
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        }

        if (
            self.triple_swap_day is not None
            and self.triple_swap_day not in valid_days
        ):
            raise ValueError("Invalid triple swap day.")

        for name, value in {
            "swap_long": self.swap_long,
            "swap_short": self.swap_short,
        }.items():
            if value is not None:
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                ):
                    raise ValueError(
                        f"{name} must be a finite number."
                    )

        if self.tick_value is not None:
            if (
                isinstance(self.tick_value, bool)
                or not isinstance(self.tick_value, (int, float))
                or not math.isfinite(self.tick_value)
                or self.tick_value <= 0
            ):
                raise ValueError(
                    "Tick value must be a positive finite number."
                )

        # Stops level
        if self.stops_level is not None:
            if (
                isinstance(self.stops_level, bool)
                or not isinstance(self.stops_level, int)
                or self.stops_level < 0
            ):
                raise ValueError(
                    "Stops level must be a non-negative integer."
                )

        # Execution mode
        if self.execution_mode not in {None, "fill_or_kill"}:
            raise ValueError("Invalid execution mode.")

        # GTC mode
        if self.gtc_mode not in {None, "good_till_cancelled"}:
            raise ValueError("Invalid GTC mode.")

        # Order types
        valid_order_types = {
            "market",
            "limit",
            "stop",
            "stop_limit",
            "stop_loss",
            "take_profit",
        }

        if not isinstance(self.order_types, tuple):
            raise ValueError("Order types must be a tuple.")

        if any(
            order_type not in valid_order_types
            for order_type in self.order_types
        ):
            raise ValueError("Unsupported order type.")

        if len(set(self.order_types)) != len(self.order_types):
            raise ValueError("Duplicate order types are not allowed.")

        # Swap multipliers
        if not isinstance(self.swap_multipliers, tuple):
            raise ValueError("Swap multipliers must be a tuple.")

        seen_swap_days = set()

        for item in self.swap_multipliers:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValueError(
                    "Each swap multiplier must contain a day and value."
                )

            day, multiplier = item

            if day not in valid_days:
                raise ValueError("Invalid swap multiplier day.")

            if day in seen_swap_days:
                raise ValueError("Duplicate swap multiplier day.")

            if (
                isinstance(multiplier, bool)
                or not isinstance(multiplier, (int, float))
                or not math.isfinite(multiplier)
                or multiplier < 0
            ):
                raise ValueError(
                    "Swap multipliers must be finite, "
                    "non-negative numbers."
                )

            seen_swap_days.add(day)

        # Trading sessions
        if not isinstance(self.trading_sessions, tuple):
            raise ValueError("Trading sessions must be a tuple.")

        seen_session_days = set()

        for session in self.trading_sessions:
            if not isinstance(session, TradingSession):
                raise TypeError(
                    "Trading sessions must contain TradingSession objects."
                )

            if session.day in seen_session_days:
                raise ValueError("Duplicate trading session days.")

            seen_session_days.add(session.day)

    def normalize_quantity(self, quantity: float) -> float:
        """
        Round quantity down to the broker's permitted quantity step.
        """

        if (
            isinstance(quantity, bool)
            or not isinstance(quantity, (int, float))
            or not math.isfinite(quantity)
            or quantity <= 0
        ):
            raise ValueError(
                "Quantity must be a positive finite number."
            )

        quantity_decimal = Decimal(str(quantity))
        minimum = Decimal(str(self.min_quantity))
        maximum = Decimal(str(self.max_quantity))
        step = Decimal(str(self.quantity_step))

        if quantity_decimal < minimum:
            raise ValueError(
                "Quantity is below the broker's minimum."
            )

        if quantity_decimal > maximum:
            raise ValueError(
                "Quantity exceeds the broker's maximum."
            )

        steps = (
            (quantity_decimal - minimum) / step
        ).to_integral_value(rounding=ROUND_DOWN)

        normalized = minimum + steps * step

        return float(normalized)

    def validate_price(self, price: float) -> float:
        """Validate and round a price to the instrument precision."""

        if (
            isinstance(price, bool)
            or not isinstance(price, (int, float))
            or not math.isfinite(price)
            or price <= 0
        ):
            raise ValueError(
                "Price must be a positive finite number."
            )

        rounded = round(price, self.price_precision)

        if rounded <= 0:
            raise ValueError(
                "Price is invalid at the configured precision."
            )

        return rounded