from datetime import datetime, timezone

import pytest

from app.backtesting.deriv_instruments import DERIV_TRADING_SESSIONS
from app.backtesting.session_manager import TradingSessionManager


@pytest.fixture
def session_manager():
    return TradingSessionManager(
        trading_sessions=DERIV_TRADING_SESSIONS,
        broker_timezone="UTC",
    )


def test_sunday_trading_opens_at_2210(session_manager):
    assert session_manager.is_trading_open(
        datetime(2026, 1, 4, 22, 10, tzinfo=timezone.utc)
    )


def test_sunday_trading_is_closed_before_2210(session_manager):
    assert not session_manager.is_trading_open(
        datetime(2026, 1, 4, 22, 9, tzinfo=timezone.utc)
    )


def test_monday_trading_is_open_at_midnight(session_manager):
    assert session_manager.is_trading_open(
        datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc)
    )


def test_monday_trading_closes_for_session_break(session_manager):
    assert not session_manager.is_trading_open(
        datetime(2026, 1, 5, 22, 5, tzinfo=timezone.utc)
    )


def test_monday_trading_reopens_at_2210(session_manager):
    assert session_manager.is_trading_open(
        datetime(2026, 1, 5, 22, 10, tzinfo=timezone.utc)
    )


def test_friday_trading_closes_at_2155(session_manager):
    assert not session_manager.is_trading_open(
        datetime(2026, 1, 9, 21, 55, tzinfo=timezone.utc)
    )


def test_friday_trading_is_open_before_2155(session_manager):
    assert session_manager.is_trading_open(
        datetime(2026, 1, 9, 21, 54, tzinfo=timezone.utc)
    )


def test_saturday_trading_is_closed(session_manager):
    assert not session_manager.is_trading_open(
        datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)
    )


def test_timezone_conversion():
    manager = TradingSessionManager(
        trading_sessions=DERIV_TRADING_SESSIONS,
        broker_timezone="Africa/Lagos",
    )

    # 21:10 UTC is 22:10 in Lagos.
    assert manager.is_trading_open(
        datetime(2026, 1, 4, 21, 10, tzinfo=timezone.utc)
    )


def test_missing_timezone_rejects_session_check():
    manager = TradingSessionManager(
        trading_sessions=DERIV_TRADING_SESSIONS,
    )

    with pytest.raises(ValueError, match="timezone"):
        manager.is_trading_open(
            datetime(2026, 1, 4, 22, 10, tzinfo=timezone.utc)
        )


def test_naive_timestamp_is_rejected():
    manager = TradingSessionManager(
        trading_sessions=DERIV_TRADING_SESSIONS,
        broker_timezone="UTC",
    )

    with pytest.raises(ValueError, match="timezone-aware"):
        manager.is_trading_open(datetime(2026, 1, 4, 22, 10))


def test_invalid_timezone_is_rejected():
    with pytest.raises(ValueError, match="Unknown broker timezone"):
        TradingSessionManager(
            trading_sessions=DERIV_TRADING_SESSIONS,
            broker_timezone="Invalid/Timezone",
        )

def test_interval_inside_trading_session(session_manager):
    start = datetime(
        2026, 1, 5, 10, 0, tzinfo=timezone.utc
    )
    end = datetime(
        2026, 1, 5, 10, 15, tzinfo=timezone.utc
    )

    assert session_manager.is_interval_tradable(start, end)


def test_interval_crossing_session_break_is_rejected(session_manager):
    start = datetime(
        2026, 1, 5, 21, 55, tzinfo=timezone.utc
    )
    end = datetime(
        2026, 1, 5, 22, 10, tzinfo=timezone.utc
    )

    assert not session_manager.is_interval_tradable(start, end)


def test_interval_crossing_friday_close_is_rejected(session_manager):
    start = datetime(
        2026, 1, 9, 21, 45, tzinfo=timezone.utc
    )
    end = datetime(
        2026, 1, 9, 22, 0, tzinfo=timezone.utc
    )

    assert not session_manager.is_interval_tradable(start, end)


def test_interval_outside_session_is_rejected(session_manager):
    start = datetime(
        2026, 1, 10, 10, 0, tzinfo=timezone.utc
    )
    end = datetime(
        2026, 1, 10, 10, 15, tzinfo=timezone.utc
    )

    assert not session_manager.is_interval_tradable(start, end)


def test_interval_requires_timezone(session_manager):
    with pytest.raises(ValueError, match="timezone-aware"):
        session_manager.is_interval_tradable(
            datetime(2026, 1, 5, 10, 0),
            datetime(2026, 1, 5, 10, 15),
        )


def test_interval_rejects_end_before_start(session_manager):
    start = datetime(
        2026, 1, 5, 10, 15, tzinfo=timezone.utc
    )
    end = datetime(
        2026, 1, 5, 10, 0, tzinfo=timezone.utc
    )

    with pytest.raises(ValueError, match="later"):
        session_manager.is_interval_tradable(start, end)
