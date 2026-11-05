from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal


Direction = Literal["BUY", "SELL"]

OrderStatus = Literal[
    "pending",
    "filled",
    "expired",
    "cancelled",
]

TradeStatus = Literal[
    "open",
    "win",
    "loss",
    "breakeven",
]


@dataclass
class BacktestConfig:
    """Settings controlling a backtest."""

    symbol: str = "EUR/USD"

    broker_name: str = "default"

    account_currency: str = "USD"

    commission_currency: str = "USD"

    initial_balance: float = 10_000.0

    min_risk_reward: float = 2.0

    pending_order_expiry_candles: int = 16

    zone_proximity_pct: float = 0.002

    stop_buffer_pct: float = 0.001

    spread_price: float = 0.0

    slippage_price: float = 0.0

    commission_per_lot: float = 0.0

    lot_size: float = 0.01

    # Broker trading-session enforcement.
    # Disabled by default until the broker timezone is verified.
    enforce_trading_sessions: bool = False

    broker_timezone: str | None = None


@dataclass
class PendingOrder:
    """A limit order waiting for its entry price."""

    order_id: str

    symbol: str

    direction: Direction

    entry_price: float

    stop_loss: float

    take_profit: float

    quantity: float

    placed_at: datetime

    expires_at_index: int

    signal_timestamp: datetime

    status: OrderStatus = "pending"


@dataclass
class Trade:
    """A simulated trade, whether open or completed."""

    trade_id: str

    order_id: str

    symbol: str

    direction: Direction

    entry_price: float

    stop_loss: float

    take_profit: float

    opened_at: datetime

    quantity: float

    status: TradeStatus = "open"

    closed_at: datetime | None = None

    exit_price: float | None = None

    gross_profit: float = 0.0

    commission: float = 0.0

    net_profit: float = 0.0

    exit_reason: str | None = None


@dataclass
class EquitySnapshot:
    """Represents the account's financial state at a specific time."""

    timestamp: datetime

    balance: float

    unrealized_profit: float

    equity: float


@dataclass
class BacktestResult:
    """The complete output of a backtest."""

    symbol: str

    initial_balance: float

    final_balance: float

    started_at: datetime | None = None

    ended_at: datetime | None = None

    total_candles: int = 0

    total_signals: int = 0

    total_orders: int = 0

    filled_orders: int = 0

    expired_orders: int = 0

    cancelled_orders: int = 0

    trades: list[Trade] = field(default_factory=list)

    pending_orders: list[PendingOrder] = field(
        default_factory=list
    )

    equity_curve: list[EquitySnapshot] = field(default_factory=list)

    metrics: dict[str, Any] = field(default_factory=dict)

    warnings: list[str] = field(default_factory=list)
