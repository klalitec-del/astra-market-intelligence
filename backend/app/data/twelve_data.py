from datetime import date, datetime, timezone
import copy
import threading
import time
import json
import math
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from fastapi import HTTPException

from app.data.candle_utils import filter_completed_candles

load_dotenv()

BASE_URL = "https://api.twelvedata.com/time_series"

TIMEFRAME_INTERVALS = {
    "M15": "15min",
    "H1": "1h",
    "H4": "4h",
    "1D": "1day",
}

CACHE_TTL = {
    "M15": 60,
    "H1": 300,
    "H4": 900,
    "1D": 3600,
}

MAX_HISTORICAL_CANDLES = 5000


def _parse_provider_timestamp(
    raw_timestamp: str,
    timeframe: str,
    exchange_timezone: str | None = None,
) -> datetime:
    """Parse provider timestamps and normalize them to UTC."""

    if not isinstance(raw_timestamp, str):
        raise ValueError("Candle timestamp must be a string.")

    if timeframe == "1D":
        if not isinstance(exchange_timezone, str) or not exchange_timezone:
            raise ValueError(
                "Daily candles require provider exchange_timezone metadata."
            )

        try:
            local_timezone = ZoneInfo(exchange_timezone)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(
                f"Invalid provider exchange timezone: {exchange_timezone}"
            ) from error

        try:
            parsed = datetime.strptime(raw_timestamp, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            parsed = datetime.strptime(raw_timestamp, "%Y-%m-%d")

        parsed = parsed.replace(tzinfo=local_timezone)

    else:
        parsed = datetime.strptime(
            raw_timestamp,
            "%Y-%m-%d %H:%M:%S",
        ).replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def validate_date_range(
    start_date: str,
    end_date: str,
) -> tuple[str, str]:
    """
    Validate and normalize a historical date range.

    Accepts YYYY-MM-DD or timezone-aware ISO datetime strings.
    Datetime values are normalized to UTC.
    """

    def normalize(value: str, field_name: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"{field_name} must be a non-empty date string."
            )

        value = value.strip()

        try:
            parsed_date = date.fromisoformat(value)

            if len(value) == 10:
                return parsed_date.isoformat()

        except ValueError:
            pass

        try:
            parsed_datetime = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except ValueError as error:
            raise ValueError(
                f"{field_name} must use YYYY-MM-DD or ISO datetime format."
            ) from error

        if (
            parsed_datetime.tzinfo is None
            or parsed_datetime.utcoffset() is None
        ):
            raise ValueError(
                f"{field_name} datetime must include timezone information."
            )

        return (
            parsed_datetime
            .astimezone(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )

    normalized_start = normalize(start_date, "start_date")
    normalized_end = normalize(end_date, "end_date")

    def comparable(value: str) -> datetime:
        if len(value) == 10:
            return datetime.combine(
                date.fromisoformat(value),
                datetime.min.time(),
                tzinfo=timezone.utc,
            )

        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    if comparable(normalized_start) > comparable(normalized_end):
        raise ValueError(
            "start_date must not be later than end_date."
        )

    return normalized_start, normalized_end


# In-memory cache.
# Key: (symbol, timeframe, count) for live requests.
# Historical requests use (symbol, timeframe, "range", start, end).
_market_data_cache = {}
_cache_lock = threading.Lock()


SUPPORTED_SYMBOLS = {
    "EUR/USD",
    "GBP/USD",
    "USD/JPY",
    "AUD/USD",
    "USD/CAD",
    "EUR/GBP",
    "NZD/USD",
    "USD/CHF",
    "EUR/JPY",
    "GBP/JPY",
    "XAU/USD",
    "XAG/USD",
    "XPT/USD",
    "XPD/USD",
    "WTI",
    "BRENT",
    "NATGAS",
    "BTC/USD",
    "ETH/USD",
    "SOL/USD",
    "XRP/USD",
    "LTC/USD",
    "SPX",
    "NDX",
    "DJI",
    "DAX",
    "FTSE",
    "AAPL",
    "MSFT",
    "NVDA",
    "AMZN",
    "TSLA",
}


def _fetch_candles_from_provider(
    symbol: str = "EUR/USD",
    timeframe: str = "M15",
    count: int = 120,
    start_date: str | None = None,
    end_date: str | None = None,
    now: datetime | None = None,
) -> dict:
    """Fetch OHLC candles from Twelve Data."""

    api_key = os.getenv("TWELVE_DATA_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Twelve Data API key is not configured.",
        )

    symbol = symbol.strip().upper()

    if symbol not in SUPPORTED_SYMBOLS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unsupported symbol: {symbol}. "
                "Choose a symbol from the instrument list."
            ),
        )

    if timeframe not in TIMEFRAME_INTERVALS:
        raise HTTPException(
            status_code=422,
            detail="Unsupported timeframe.",
        )

    historical_request = (
        start_date is not None or end_date is not None
    )

    params_dict = {
        "symbol": symbol,
        "interval": TIMEFRAME_INTERVALS[timeframe],
        "timezone": "UTC",
        "apikey": api_key,
    }

    if historical_request:
        if start_date is None or end_date is None:
            raise HTTPException(
                status_code=422,
                detail="Both start_date and end_date are required.",
            )

        try:
            start_date, end_date = validate_date_range(
                start_date, end_date
            )
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail=str(error),
            ) from error

        params_dict["start_date"] = start_date
        params_dict["end_date"] = end_date

    else:
        if (
            not isinstance(count, int)
            or isinstance(count, bool)
            or not 30 <= count <= 500
        ):
            raise HTTPException(
                status_code=422,
                detail="Count must be between 30 and 500.",
            )

        params_dict["outputsize"] = count

    params = urlencode(params_dict)

    request = Request(
        f"{BASE_URL}?{params}",
        headers={
            "User-Agent": "AstraMarketIntelligence/0.2",
        },
    )

    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(
                response.read().decode("utf-8")
            )

    except HTTPError as error:
        if error.code in (401, 403):
            raise HTTPException(
                status_code=502,
                detail=(
                    "Twelve Data rejected the request. "
                    "Check the API key and account access."
                ),
            ) from error

        raise HTTPException(
            status_code=502,
            detail="Twelve Data returned an HTTP error.",
        ) from error

    except (URLError, TimeoutError, OSError) as error:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to Twelve Data.",
        ) from error

    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(
            status_code=502,
            detail="Twelve Data returned an invalid response.",
        ) from error

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=502,
            detail="Unexpected response from Twelve Data.",
        )

    if payload.get("status") == "error" or "values" not in payload:
        raise HTTPException(
            status_code=502,
            detail=(
                f"Twelve Data could not provide candles for {symbol}. "
                "The symbol may be unavailable on your plan, "
                "unsupported, or temporarily unavailable."
            ),
        )

    raw_values = payload["values"]

    if not isinstance(raw_values, list):
        raise HTTPException(
            status_code=502,
            detail="Twelve Data returned malformed candle data.",
        )

    if len(raw_values) > MAX_HISTORICAL_CANDLES:
        raise HTTPException(
            status_code=502,
            detail=(
                "Twelve Data returned more than the permitted "
                "5,000 candles in one request."
            ),
        )

    if len(raw_values) < 10:
        raise HTTPException(
            status_code=502,
            detail="Twelve Data returned too few candles for analysis.",
        )

    meta = payload.get("meta")

    if not isinstance(meta, dict):
        meta = {}

    exchange_timezone = meta.get("exchange_timezone")

    candles = []

    try:
        for item in raw_values:
            raw_timestamp = item["datetime"]

            timestamp = _parse_provider_timestamp(
                raw_timestamp=raw_timestamp,
                timeframe=timeframe,
                exchange_timezone=exchange_timezone,
            )

            candle = {
                "timestamp": timestamp.isoformat(),
                "open": float(item["open"]),
                "high": float(item["high"]),
                "low": float(item["low"]),
                "close": float(item["close"]),
                "volume": None,
            }

            open_price = candle["open"]
            high_price = candle["high"]
            low_price = candle["low"]
            close_price = candle["close"]

            prices = [
                open_price,
                high_price,
                low_price,
                close_price,
            ]

            if not all(math.isfinite(price) for price in prices):
                raise ValueError("Non-finite price.")

            if high_price < max(open_price, close_price, low_price):
                raise ValueError("Invalid candle high.")

            if low_price > min(open_price, close_price, high_price):
                raise ValueError("Invalid candle low.")

            candles.append(candle)

    except (KeyError, TypeError, ValueError, OverflowError) as error:
        raise HTTPException(
            status_code=502,
            detail="Twelve Data returned malformed candle data.",
        ) from error

    candles.sort(key=lambda candle: candle["timestamp"])

    timestamps = [
        candle["timestamp"]
        for candle in candles
    ]

    if len(timestamps) != len(set(timestamps)):
        raise HTTPException(
            status_code=502,
            detail="Twelve Data returned duplicate candle timestamps.",
        )

    excluded_incomplete_candles = 0
    original_count = len(candles)

    if timeframe == "1D":
        try:
            exchange_tz = ZoneInfo(exchange_timezone)
            reference_time = now if now is not None else datetime.now(timezone.utc)

            if reference_time.tzinfo is None or reference_time.utcoffset() is None:
                raise ValueError("Reference time must be timezone-aware.")

            current_exchange_date = reference_time.astimezone(exchange_tz).date()

            candles = [
                candle
                for candle in candles
                if datetime.fromisoformat(candle["timestamp"])
                .astimezone(exchange_tz).date() < current_exchange_date
            ]

        except (ValueError, TypeError, OverflowError, KeyError) as error:
            raise HTTPException(
                status_code=502,
                detail="Could not validate Daily candle completion.",
            ) from error

    else:
        try:
            candles = filter_completed_candles(
                candles=candles,
                timeframe=timeframe,
                buffer_seconds=60,
            )

        except ValueError as error:
            raise HTTPException(
                status_code=502,
                detail="Could not validate candle completion.",
            ) from error

    excluded_incomplete_candles = original_count - len(candles)

    if len(candles) < 10:
        raise HTTPException(
            status_code=502,
            detail=(
                "Too few completed candles remain after "
                "excluding unfinished candles."
            ),
        )

    meta = payload.get("meta")

    if isinstance(meta, dict):
        provider_symbol = meta.get("symbol")

        if provider_symbol:
            normalized_provider_symbol = (
                str(provider_symbol).strip().upper()
            )

            if normalized_provider_symbol != symbol:
                raise HTTPException(
                    status_code=502,
                    detail=(
                        "Twelve Data returned a different symbol "
                        "than requested. The data has been rejected."
                    ),
                )

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "data_source": "TWELVE_DATA",
        "exchange_timezone": exchange_timezone,
        "candles_excluded_as_incomplete": excluded_incomplete_candles,
        "warning": (
            "Prices are supplied by Twelve Data and may differ "
            "from Exness prices. Check data freshness and confirm "
            "the instrument matches your broker before trading."
        ),
        "candles": candles,
        
    }


def fetch_candles(
    symbol: str = "EUR/USD",
    timeframe: str = "M15",
    count: int = 120,
    force_refresh: bool = False,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """
    Fetch live candles or a bounded historical date range.

    Historical requests use a cache key containing both dates and never
    fall back to stale data, because stale historical data could silently
    invalidate a backtest.
    """

    historical_request = (
        start_date is not None or end_date is not None
    )

    if historical_request:
        if start_date is None or end_date is None:
            raise HTTPException(
                status_code=422,
                detail="Both start_date and end_date are required.",
            )

        try:
            normalized_start, normalized_end = validate_date_range(
                start_date, end_date
            )
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail=str(error),
            ) from error

        cache_key = (
            symbol.strip().upper(),
            timeframe,
            "range",
            normalized_start,
            normalized_end,
        )

        ttl = 3600

    else:
        normalized_start = normalized_end = None

        cache_key = (
            symbol.strip().upper(),
            timeframe,
            count,
        )

        ttl = CACHE_TTL.get(timeframe)

    if ttl is None:
        return _fetch_candles_from_provider(
            symbol=symbol,
            timeframe=timeframe,
            count=count,
        )

    now = time.monotonic()

    with _cache_lock:
        cached_entry = _market_data_cache.get(cache_key)

    if cached_entry and not force_refresh:
        age = now - cached_entry["fetched_at"]

        if age < ttl:
            result = copy.deepcopy(cached_entry["data"])
            result["data_source"] = "TWELVE_DATA_CACHE"
            result["cache_hit"] = True
            result["cached_at"] = cached_entry["cached_at"]
            result["cache_age_seconds"] = round(age, 2)
            result["stale"] = False

            return result

    try:
        if historical_request:
            result = _fetch_candles_from_provider(
                symbol=symbol.strip().upper(),
                timeframe=timeframe,
                start_date=normalized_start,
                end_date=normalized_end,
            )

        else:
            # Preserve compatibility with existing live-data tests.
            result = _fetch_candles_from_provider(
                symbol=symbol.strip().upper(),
                timeframe=timeframe,
                count=count,
            )

    except HTTPException as error:
        # Stale fallback is allowed for live data only.
        if (
            not historical_request
            and error.status_code in (502, 503)
            and cached_entry is not None
        ):
            stale_result = copy.deepcopy(cached_entry["data"])
            stale_result["data_source"] = "TWELVE_DATA_CACHE_STALE"
            stale_result["cache_hit"] = True
            stale_result["cached_at"] = cached_entry["cached_at"]

            stale_result["cache_age_seconds"] = round(
                time.monotonic() - cached_entry["fetched_at"], 2
            )

            stale_result["stale"] = True

            stale_result["warning"] = (
                stale_result.get("warning", "")
                + " The provider could not refresh the data. "
                "Expired cached candles are being returned."
            )

            return stale_result

        raise

    cached_at = datetime.now(timezone.utc).isoformat()

    result = copy.deepcopy(result)

    with _cache_lock:
        _market_data_cache[cache_key] = {
            "data": copy.deepcopy(result),
            "fetched_at": time.monotonic(),
            "cached_at": cached_at,
        }

    result["cache_hit"] = False
    result["cached_at"] = cached_at
    result["cache_age_seconds"] = 0
    result["stale"] = False

    return result