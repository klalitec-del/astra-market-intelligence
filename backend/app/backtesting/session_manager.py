from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class TradingSessionManager:
    """Checks instrument trading sessions in the broker's timezone."""

    def __init__(self, trading_sessions, broker_timezone=None):
        if not isinstance(trading_sessions, (list, tuple)):
            raise ValueError("trading_sessions must be a list or tuple.")

        self.trading_sessions = trading_sessions
        self.broker_timezone = None

        if broker_timezone is not None:
            if not isinstance(broker_timezone, str) or not broker_timezone:
                raise ValueError("broker_timezone must be a non-empty string.")

            try:
                self.broker_timezone = ZoneInfo(broker_timezone)
            except ZoneInfoNotFoundError as error:
                raise ValueError(
                    f"Unknown broker timezone: {broker_timezone}"
                ) from error

    def _get_local_datetime(self, timestamp):
        if (
            not isinstance(timestamp, datetime)
            or timestamp.tzinfo is None
            or timestamp.utcoffset() is None
        ):
            raise ValueError("timestamp must be timezone-aware.")

        if self.broker_timezone is None:
            raise ValueError(
                "Broker timezone has not been configured. "
                "Trading-session checks cannot be performed."
            )

        return timestamp.astimezone(self.broker_timezone)

    @staticmethod
    def _time_to_minutes(value):
        if not isinstance(value, str):
            raise ValueError("Session times must be strings.")

        if value == "24:00":
            return 1440

        try:
            parsed = time.fromisoformat(value)
        except ValueError as error:
            raise ValueError(f"Invalid session time: {value}") from error

        if parsed.second != 0 or parsed.microsecond != 0:
            raise ValueError("Session times must use whole minutes.")

        return parsed.hour * 60 + parsed.minute

    def is_trading_open(self, timestamp):
        """Return whether trading is open at the supplied instant."""

        local_time = self._get_local_datetime(timestamp)

        weekday = local_time.strftime("%A")
        current_minutes = local_time.hour * 60 + local_time.minute

        for session in self.trading_sessions:
            if session.day != weekday:
                continue

            for start, end in session.trade_sessions:
                start_minutes = self._time_to_minutes(start)
                end_minutes = self._time_to_minutes(end)

                if start_minutes <= current_minutes < end_minutes:
                    return True

        return False

    def is_interval_tradable(self, start_time, end_time):
        """
        Return True only when the entire interval falls
        within one continuous trading session.
        """

        start = self._get_local_datetime(start_time)
        end = self._get_local_datetime(end_time)

        if end <= start:
            raise ValueError(
                "end_time must be later than start_time."
            )

        current_date = start.date()
        final_date = end.date()

        while current_date <= final_date:
            weekday = current_date.strftime("%A")

            for session in self.trading_sessions:
                if session.day != weekday:
                    continue

                for session_start, session_end in session.trade_sessions:
                    start_minutes = self._time_to_minutes(session_start)
                    end_minutes = self._time_to_minutes(session_end)

                    midnight = datetime.combine(
                        current_date,
                        time.min,
                        tzinfo=self.broker_timezone,
                    )

                    session_open = midnight + timedelta(
                        minutes=start_minutes
                    )

                    session_close = midnight + timedelta(
                        minutes=end_minutes
                    )

                    if start >= session_open and end <= session_close:
                        return True

            current_date += timedelta(days=1)

        return False