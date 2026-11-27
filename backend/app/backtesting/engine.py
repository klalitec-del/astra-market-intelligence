import math
from datetime import datetime, timedelta
from uuid import uuid4

from app.backtesting.metrics import calculate_metrics
from app.backtesting.data_loader import HistoricalMarketData
from app.backtesting.timeframe_sync import get_candle_close_time
from app.backtesting.currency_conversion import get_conversion_rate
from app.backtesting.execution import (
    check_trade_exit,
    close_trade,
    check_limit_order_fill,
    open_trade,
)
from app.backtesting.models import (
    BacktestConfig,
    BacktestResult,
    PendingOrder,
    EquitySnapshot,
)
from app.backtesting.strategy import evaluate_strategy
from app.backtesting.instruments import InstrumentSpec
from app.backtesting.equity import calculate_total_unrealized_profit
from app.backtesting.session_manager import TradingSessionManager


class BacktestEngine:
    """Coordinates the execution of a historical backtest."""

    def __init__(
        self,
        config: BacktestConfig,
        instrument: InstrumentSpec,
    ):
        if not isinstance(config, BacktestConfig):
            raise ValueError(
                "config must be a BacktestConfig instance."
            )

        if not isinstance(instrument, InstrumentSpec):
            raise ValueError(
                "instrument must be an InstrumentSpec instance."
            )

        if config.symbol.upper() != instrument.symbol.upper():
            raise ValueError(
                "Config symbol does not match instrument."
            )

        if (
            isinstance(config.initial_balance, bool)
            or not isinstance(config.initial_balance, (int, float))
            or not math.isfinite(config.initial_balance)
            or config.initial_balance <= 0
        ):
            raise ValueError(
                "Initial balance must be a positive finite number."
            )

        self.config = config
        self.instrument = instrument

        # Validate and normalize account and commission currencies.
        for currency_name in (
            "account_currency",
            "commission_currency",
        ):
            currency = getattr(self.config, currency_name)

            if (
                not isinstance(currency, str)
                or len(currency.strip()) != 3
                or not currency.strip().isalpha()
            ):
                raise ValueError(
                    f"{currency_name} must be a valid "
                    "three-letter currency code."
                )

            setattr(
                self.config,
                currency_name,
                currency.strip().upper(),
            )

        self.session_manager = None

        if not isinstance(config.enforce_trading_sessions, bool):
            raise ValueError(
                "enforce_trading_sessions must be a boolean."
            )

        if config.broker_timezone is not None:
            if (
                not isinstance(config.broker_timezone, str)
                or not config.broker_timezone.strip()
            ):
                raise ValueError(
                    "broker_timezone must be a non-empty string."
                )

        if config.enforce_trading_sessions:
            if not config.broker_timezone:
                raise ValueError(
                    "broker_timezone is required when trading-session "
                    "enforcement is enabled."
                )

            if not instrument.trading_sessions:
                raise ValueError(
                    "Instrument has no trading-session schedule."
                )

            self.session_manager = TradingSessionManager(
                trading_sessions=instrument.trading_sessions,
                broker_timezone=config.broker_timezone,
            )

        self.balance = float(config.initial_balance)
        self.result: BacktestResult | None = None
        self.market_data: HistoricalMarketData | None = None

    def initialize_result(self, market_data: HistoricalMarketData):
        """Initialize the result object from historical market data."""

        if not isinstance(market_data, HistoricalMarketData):
            raise ValueError(
                "market_data must be a HistoricalMarketData instance."
            )

        if market_data.symbol.upper() != self.instrument.symbol.upper():
            raise ValueError(
                "Market data symbol does not match instrument."
            )

        self.market_data = market_data

        self.result = BacktestResult(
            symbol=market_data.symbol,
            initial_balance=self.config.initial_balance,
            final_balance=self.config.initial_balance,
            total_candles=market_data.total_candles,
            warnings=list(market_data.warnings),
        )

        return self.result

    def build_timeline(self, market_data: HistoricalMarketData):
        """Build a chronological timeline from completed 15M candles."""

        if not isinstance(market_data, HistoricalMarketData):
            raise ValueError(
                "market_data must be a HistoricalMarketData instance."
            )

        if market_data.symbol.upper() != self.instrument.symbol.upper():
            raise ValueError(
                "Market data symbol does not match instrument."
            )

        candles = market_data.timeframe_data.get("15M", [])

        timeline = []

        for candle in candles:
            close_time = get_candle_close_time(candle, "15M")

            timeline.append({
                "close_time": close_time,
                "candle": candle,
            })

        timeline.sort(key=lambda item: item["close_time"])

        for index, item in enumerate(timeline):
            item["index"] = index

        return timeline

    def get_profit_conversion_rate(
        self,
        decision_time: datetime,
    ) -> float:
        """Convert instrument profit currency into account currency."""

        if self.market_data is None:
            raise RuntimeError(
                "Market data has not been initialized."
            )

        return get_conversion_rate(
            from_currency=self.instrument.profit_currency,
            to_currency=self.config.account_currency,
            decision_time=decision_time,
            conversion_data=self.market_data.conversion_data,
        )

    def get_commission_conversion_rate(
        self,
        decision_time: datetime,
    ) -> float:
        """Convert commission currency into account currency."""

        # No conversion is necessary when commission is zero.
        if self.config.commission_per_lot == 0:
            return 1.0

        if self.market_data is None:
            raise RuntimeError(
                "Market data has not been initialized."
            )

        return get_conversion_rate(
            from_currency=self.config.commission_currency,
            to_currency=self.config.account_currency,
            decision_time=decision_time,
            conversion_data=self.market_data.conversion_data,
        )

    def process_open_trades(self, candle, candle_close_time):
        """Check open trades for stop-loss or take-profit exits."""

        if self.result is None:
            raise ValueError(
                "Backtest result has not been initialized."
            )

        closed_trades = []

        for trade in self.result.trades:
            if trade.status != "open":
                continue

            exit_data = check_trade_exit(
                trade=trade,
                candle=candle,
                spread_price=self.config.spread_price,
                slippage_price=self.config.slippage_price,
            )

            if exit_data is None:
                continue

            # Convert trading profit into account currency.
            conversion_rate = self.get_profit_conversion_rate(
                candle_close_time
            )

            # Convert exit commission into account currency.
            commission_conversion_rate = (
                self.get_commission_conversion_rate(
                    candle_close_time
                )
            )

            close_trade(
                trade=trade,
                exit_price=exit_data["exit_price"],
                closed_at=candle_close_time,
                instrument=self.instrument,
                commission_per_lot=self.config.commission_per_lot,
                exit_reason=exit_data["exit_reason"],
                conversion_rate=conversion_rate,
                commission_conversion_rate=commission_conversion_rate,
            )

            self.balance += trade.net_profit
            closed_trades.append(trade)

        self.result.final_balance = self.balance

        return closed_trades

    def record_equity_snapshot(self, candle, candle_close_time):
        """Record account equity at the close of a candle."""

        if self.result is None:
            raise RuntimeError(
                "Backtest result must be initialized first."
            )

        if "close" not in candle:
            raise ValueError(
                "Candle must contain a closing price."
            )

        open_trades = [
            trade
            for trade in self.result.trades
            if trade.status == "open"
        ]

        if open_trades:
            # Convert unrealized trading profit.
            conversion_rate = self.get_profit_conversion_rate(
                candle_close_time
            )

            # Convert estimated exit commission.
            commission_conversion_rate = (
                self.get_commission_conversion_rate(
                    candle_close_time
                )
            )

        else:
            conversion_rate = 1.0
            commission_conversion_rate = 1.0

        unrealized_profit = calculate_total_unrealized_profit(
            trades=self.result.trades,
            current_prices={
                self.config.symbol: candle["close"],
            },
            instrument=self.instrument,
            spread_price=self.config.spread_price,
            commission_per_lot=self.config.commission_per_lot,
            conversion_rate=conversion_rate,
            commission_conversion_rate=commission_conversion_rate,
        )

        equity = self.balance + unrealized_profit

        snapshot = EquitySnapshot(
            timestamp=candle_close_time,
            balance=self.balance,
            unrealized_profit=unrealized_profit,
            equity=equity,
        )

        self.result.equity_curve.append(snapshot)

        return snapshot

    def is_candle_interval_tradable(
        self,
        candle,
        candle_close_time,
    ):
        """Check whether the entire 15M candle is tradable."""

        if self.session_manager is None:
            return True

        candle_open_time = candle_close_time - timedelta(minutes=15)

        return self.session_manager.is_interval_tradable(
            start_time=candle_open_time,
            end_time=candle_close_time,
        )

    def process_pending_orders(self, candle, candle_close_time):
        """Check pending orders and open trades when orders are filled."""

        if self.result is None:
            raise ValueError(
                "Backtest result has not been initialized."
            )

        filled_trades = []

        if not self.is_candle_interval_tradable(
            candle,
            candle_close_time,
        ):
            return filled_trades

        for order in self.result.pending_orders:
            if order.status != "pending":
                continue

            fill_price = check_limit_order_fill(
                order=order,
                candle=candle,
                spread_price=self.config.spread_price,
            )

            if fill_price is None:
                continue

            # Convert entry commission into account currency.
            commission_conversion_rate = (
                self.get_commission_conversion_rate(
                    candle_close_time
                )
            )

            trade = open_trade(
                order=order,
                fill_price=fill_price,
                opened_at=candle_close_time,
                instrument=self.instrument,
                commission_per_lot=self.config.commission_per_lot,
                commission_conversion_rate=commission_conversion_rate,
            )

            self.result.trades.append(trade)
            filled_trades.append(trade)
            self.result.filled_orders += 1

        return filled_trades

    def process_expired_orders(self, candle_index: int):
        """Expire pending orders after their final eligible candle."""

        if self.result is None:
            raise RuntimeError(
                "Backtest result must be initialized before processing orders."
            )

        if isinstance(candle_index, bool) or not isinstance(candle_index, int):
            raise ValueError(
                "candle_index must be a non-negative integer."
            )

        if candle_index < 0:
            raise ValueError(
                "candle_index cannot be negative."
            )

        expired_orders = []

        for order in self.result.pending_orders:
            if (
                order.status == "pending"
                and candle_index > order.expires_at_index
            ):
                order.status = "expired"
                expired_orders.append(order)

        self.result.expired_orders += len(expired_orders)

        return expired_orders

    def process_strategy_signal(
        self,
        market_data: HistoricalMarketData,
        decision_time: datetime,
        candle_index: int,
    ):
        """Evaluate the strategy and create a pending order if eligible."""

        if self.result is None:
            raise RuntimeError(
                "Backtest result must be initialized first."
            )

        if not isinstance(market_data, HistoricalMarketData):
            raise TypeError(
                "market_data must be a HistoricalMarketData instance."
            )

        if market_data.symbol.upper() != self.config.symbol.upper():
            raise ValueError(
                "Market data symbol must match the backtest symbol."
            )

        if (
            isinstance(candle_index, bool)
            or not isinstance(candle_index, int)
            or candle_index < 0
        ):
            raise ValueError(
                "candle_index must be a non-negative integer."
            )

        if (
            not isinstance(decision_time, datetime)
            or decision_time.tzinfo is None
            or decision_time.utcoffset() is None
        ):
            raise ValueError(
                "decision_time must be a timezone-aware datetime."
            )

        if (
            self.session_manager is not None
            and not self.session_manager.is_trading_open(decision_time)
        ):
            return {
                "signal_found": False,
                "order_created": False,
                "order_rejection_reason": (
                    "Trading session is closed."
                ),
            }

        # Evaluate using only completed candles.
        signal = evaluate_strategy(
            timeframe_data=market_data.timeframe_data,
            decision_time=decision_time,
            config=self.config,
            daily_session_closes=market_data.daily_session_closes,
        )

        if not signal["signal_found"]:
            return signal

        self.result.total_signals += 1

        # Allow only one active pending order or open trade per symbol.
        has_pending_order = any(
            order.symbol == self.config.symbol
            and order.status == "pending"
            for order in self.result.pending_orders
        )

        has_open_trade = any(
            trade.symbol == self.config.symbol
            and trade.status == "open"
            for trade in self.result.trades
        )

        if has_pending_order or has_open_trade:
            signal["order_created"] = False
            signal["order_rejection_reason"] = (
                "An active pending order or open trade already exists."
            )
            return signal

        setup = signal["setup"]

        # Create a pending limit order from the generated setup.
        order = PendingOrder(
            order_id=str(uuid4()),
            symbol=self.config.symbol,
            direction=setup["direction"],
            entry_price=setup["entry_zone"]["midpoint"],
            stop_loss=setup["stop_loss"],
            take_profit=setup["take_profit"],
            quantity=self.config.lot_size,
            placed_at=decision_time,
            expires_at_index=(
                candle_index
                + self.config.pending_order_expiry_candles
            ),
            signal_timestamp=signal["signal_timestamp"],
        )

        self.result.pending_orders.append(order)
        self.result.total_orders += 1

        signal["order_created"] = True
        signal["pending_order"] = order

        return signal

    def _validate_daily_session_closes(
        self,
        market_data: HistoricalMarketData,
    ) -> None:
        """Validate explicit session-close metadata for every Daily candle."""

        if not isinstance(market_data, HistoricalMarketData):
            raise TypeError(
                "market_data must be a HistoricalMarketData instance."
            )

        if not isinstance(market_data.timeframe_data, dict):
            raise ValueError(
                "timeframe_data must be a dictionary."
            )

        daily_candles = market_data.timeframe_data.get("1D", [])
        daily_session_closes = market_data.daily_session_closes

        if not isinstance(daily_candles, list):
            raise ValueError(
                "Daily timeframe data must be a list."
            )

        if not isinstance(daily_session_closes, dict):
            raise ValueError(
                "daily_session_closes must be a dictionary."
            )

        expected_timestamps = set()

        for candle in daily_candles:
            if not isinstance(candle, dict):
                raise ValueError(
                    "Every Daily candle must be a dictionary."
                )

            timestamp = candle.get("timestamp")

            if not isinstance(timestamp, str) or not timestamp:
                raise ValueError(
                    "Every Daily candle must have a valid timestamp string."
                )

            try:
                candle_time = datetime.fromisoformat(
                    timestamp.replace("Z", "+00:00")
                )
            except ValueError as error:
                raise ValueError(
                    f"Invalid Daily candle timestamp: {timestamp}"
                ) from error

            if (
                candle_time.tzinfo is None
                or candle_time.utcoffset() is None
            ):
                raise ValueError(
                    "Daily candle timestamps must be timezone-aware."
                )

            expected_timestamps.add(timestamp)

        for timestamp, close_time in daily_session_closes.items():
            if not isinstance(timestamp, str) or not timestamp:
                raise ValueError(
                    "Daily session-close keys must be non-empty strings."
                )

            if (
                not isinstance(close_time, datetime)
                or close_time.tzinfo is None
                or close_time.utcoffset() is None
            ):
                raise ValueError(
                    "Daily session-close times must be timezone-aware."
                )

        missing_timestamps = (
            expected_timestamps - daily_session_closes.keys()
        )

        if missing_timestamps:
            raise ValueError(
                "Missing explicit session-close metadata for Daily "
                f"candles: {sorted(missing_timestamps)}"
            )

        extra_timestamps = (
            daily_session_closes.keys() - expected_timestamps
        )

        if extra_timestamps:
            raise ValueError(
                "Daily session-close metadata contains timestamps "
                f"without matching candles: {sorted(extra_timestamps)}"
            )

        for timestamp in expected_timestamps:
            candle_time = datetime.fromisoformat(
                timestamp.replace("Z", "+00:00")
            )
            close_time = daily_session_closes[timestamp]

            if close_time <= candle_time:
                raise ValueError(
                    "Daily session-close time must be later than "
                    f"its candle timestamp: {timestamp}"
                )

    def run(
        self,
        market_data: HistoricalMarketData,
    ) -> BacktestResult:
        """Run the complete backtest over historical market data."""

        # Reject invalid Daily metadata before changing engine state.
        self._validate_daily_session_closes(market_data)

        # Reset the account balance for a fresh backtest.
        self.balance = float(self.config.initial_balance)

        # Initialize a new result object and retain market data.
        self.initialize_result(market_data)

        # Build the chronological sequence of 15M candles.
        timeline = self.build_timeline(market_data)

        # Handle datasets without any 15M candles.
        if not timeline:
            self.result.metrics = calculate_metrics(
                self.result.trades,
                self.result.initial_balance,
                equity_curve=self.result.equity_curve,
            )
            return self.result

        # Record the beginning and ending of the backtest.
        self.result.started_at = timeline[0]["close_time"]
        self.result.ended_at = timeline[-1]["close_time"]

        # Process each candle chronologically.
        for item in timeline:

            candle = item["candle"]
            candle_close_time = item["close_time"]
            candle_index = item["index"]

            # 1. Manage trades that were already open.
            self.process_open_trades(
                candle,
                candle_close_time,
            )

            # 2. Attempt to fill existing pending orders.
            self.process_pending_orders(
                candle,
                candle_close_time,
            )

            # 3. Expire orders that have passed their expiry index.
            self.process_expired_orders(candle_index)

            # 4. Record account equity at candle close.
            self.record_equity_snapshot(
                candle=candle,
                candle_close_time=candle_close_time,
            )

            # 5. Evaluate the strategy at the candle's close.
            self.process_strategy_signal(
                market_data=market_data,
                decision_time=candle_close_time,
                candle_index=candle_index,
            )

        # Save the final account balance.
        self.result.final_balance = self.balance

        # Calculate performance metrics.
        self.result.metrics = calculate_metrics(
            trades=self.result.trades,
            initial_balance=self.result.initial_balance,
            equity_curve=self.result.equity_curve,
        )

        return self.result