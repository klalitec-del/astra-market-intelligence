from datetime import datetime
from typing import Any

from app.analysis.multi_timeframe import (
    analyze_multiple_timeframes,
)
from app.analysis.support_resistance import (
    analyze_support_resistance,
)
from app.analysis.trade_setups import generate_trade_setup

from app.backtesting.models import BacktestConfig
from app.backtesting.timeframe_sync import (
    TIMEFRAME_DURATIONS,
    get_available_candles,
    get_candle_close_time,
)


TIMEFRAMES = ("1D", "4H", "1H", "15M")


def _no_signal(
    reason: str,
    decision_time: datetime,
    candle_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Return a consistent result when no trade signal exists."""

    return {
        "signal_found": False,
        "status": "no_signal",
        "reason": reason,
        "decision_time": decision_time,
        "signal_timestamp": None,
        "symbol": None,
        "current_price": None,
        "market_analysis": None,
        "setup": None,
        "candle_counts": candle_counts or {},
    }


def evaluate_strategy(
    timeframe_data: dict[str, list[dict[str, Any]]],
    decision_time: datetime,
    config: BacktestConfig,
    daily_session_closes: dict[str, datetime] | None = None,
) -> dict[str, Any]:
    """
    Evaluate the trading strategy at a specific historical time.

    Only candles that have completely closed by decision_time
    are passed to the analysis functions.

    This function generates signals only. It does not execute
    orders or manage trades.
    """

    if not isinstance(decision_time, datetime):
        raise ValueError("decision_time must be a datetime.")

    if (
        decision_time.tzinfo is None
        or decision_time.utcoffset() is None
    ):
        raise ValueError("decision_time must be timezone-aware.")

    if not isinstance(config, BacktestConfig):
        raise ValueError("config must be a BacktestConfig instance.")

    if not isinstance(timeframe_data, dict):
        raise ValueError("timeframe_data must be a dictionary.")

    missing_timeframes = [
        timeframe
        for timeframe in TIMEFRAMES
        if timeframe not in timeframe_data
    ]

    if missing_timeframes:
        raise ValueError(
            f"Missing timeframe data: {', '.join(missing_timeframes)}"
        )

    # Filter each timeframe to candles available at decision_time.
    available_data = {}

    for timeframe in TIMEFRAMES:
        candles = timeframe_data[timeframe]

        if not isinstance(candles, list):
            raise ValueError(
                f"{timeframe} data must be a list of candles."
            )

        if timeframe == "1D":
            available = get_available_candles(
                candles=candles,
                timeframe=timeframe,
                decision_time=decision_time,
                daily_session_closes=daily_session_closes,
            )
        else:
            available = get_available_candles(
                candles=candles,
                timeframe=timeframe,
                decision_time=decision_time,
            )

        available_data[timeframe] = available

    candle_counts = {
        timeframe: len(candles)
        for timeframe, candles in available_data.items()
    }

    # Require enough candles for the existing analysis modules.
    insufficient = [
        timeframe
        for timeframe, candles in available_data.items()
        if len(candles) < 10
    ]

    if insufficient:
        return _no_signal(
            reason=(
                "Insufficient completed candles for: "
                + ", ".join(insufficient)
            ),
            decision_time=decision_time,
            candle_counts=candle_counts,
        )

    # The most recent completed 15M candle determines current price.
    latest_15m_candle = available_data["15M"][-1]

    current_price = latest_15m_candle["close"]

    signal_timestamp = get_candle_close_time(
        latest_15m_candle,
        "15M",
    )

    # Analyse market structure across all four timeframes.
    market_analysis = analyze_multiple_timeframes(
        available_data
    )

    # Analyse support and resistance using completed 15M candles.
    support_resistance_analysis = analyze_support_resistance(
        available_data["15M"]
    )

    # Generate a candidate setup using the existing rules.
    setup_result = generate_trade_setup(
        multi_timeframe_analysis=market_analysis,
        support_resistance_analysis=support_resistance_analysis,
        current_price=current_price,
        min_risk_reward=config.min_risk_reward,
        zone_proximity_pct=config.zone_proximity_pct,
        stop_buffer_pct=config.stop_buffer_pct,
    )

    if not setup_result["setup_found"]:
        return {
            "signal_found": False,
            "status": "no_signal",
            "reason": setup_result["reason"],
            "decision_time": decision_time,
            "signal_timestamp": signal_timestamp,
            "symbol": config.symbol,
            "current_price": current_price,
            "market_analysis": market_analysis,
            "setup": None,
            "candle_counts": candle_counts,
        }

    return {
        "signal_found": True,
        "status": "signal_generated",
        "reason": setup_result["reason"],
        "decision_time": decision_time,
        "signal_timestamp": signal_timestamp,
        "symbol": config.symbol,
        "current_price": current_price,
        "market_analysis": market_analysis,
        "setup": setup_result["setup"],
        "candle_counts": candle_counts,
    }