"""Cached instrument availability checks for Twelve Data."""

from datetime import datetime, timezone
from threading import Lock
from time import monotonic

from fastapi import HTTPException

from app.data.twelve_data import SUPPORTED_SYMBOLS, fetch_candles


SUCCESS_TTL_SECONDS = 6 * 60 * 60
RESTRICTION_TTL_SECONDS = 60 * 60
TEMPORARY_FAILURE_TTL_SECONDS = 60
UNKNOWN_FAILURE_TTL_SECONDS = 5 * 60

_cache: dict[str, dict] = {}
_cache_expiry: dict[str, float] = {}
_cache_lock = Lock()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_cache(symbol: str) -> dict | None:
    with _cache_lock:
        result = _cache.get(symbol)
        expires_at = _cache_expiry.get(symbol, 0)

        if result is None or monotonic() >= expires_at:
            _cache.pop(symbol, None)
            _cache_expiry.pop(symbol, None)
            return None

        return result.copy()


def _write_cache(
    symbol: str,
    result: dict,
    ttl_seconds: int,
) -> dict:
    with _cache_lock:
        _cache[symbol] = result.copy()
        _cache_expiry[symbol] = monotonic() + ttl_seconds

    return result


def _classify_provider_error(error: HTTPException) -> tuple[str, int]:
    """Classify conservatively without guessing the provider's cause."""

    detail = str(error.detail).lower()

    if "rate limit" in detail or "too many requests" in detail:
        return "temporarily_unavailable", TEMPORARY_FAILURE_TTL_SECONDS

    if (
        "temporarily unavailable" in detail
        or "could not connect" in detail
        or "connection" in detail
        or "timeout" in detail
    ):
        return "temporarily_unavailable", TEMPORARY_FAILURE_TTL_SECONDS

    # The connector currently combines unsupported symbols, plan
    # restrictions and temporary provider errors into one message.
    # That message is not enough evidence to confirm a restriction.
    return "unknown", UNKNOWN_FAILURE_TTL_SECONDS


def get_instrument_availability(symbol: str) -> dict:
    """Return cached availability or check the provider once."""

    symbol = symbol.strip().upper()

    if symbol not in SUPPORTED_SYMBOLS:
        return {
            "symbol": symbol,
            "status": "unknown",
            "checked_at": None,
            "message": "This symbol is not in Astra's candidate instrument list.",
        }

    cached = _read_cache(symbol)

    if cached is not None:
        return cached

    try:
        result = fetch_candles(
            symbol=symbol,
            timeframe="M15",
            count=30,
        )

        if result.get("symbol", "").strip().upper() != symbol:
            status = "unknown"
            message = "The provider returned a different symbol."
            ttl = UNKNOWN_FAILURE_TTL_SECONDS
        elif len(result.get("candles", [])) < 10:
            status = "unknown"
            message = "The provider returned too few candles."
            ttl = UNKNOWN_FAILURE_TTL_SECONDS
        else:
            status = "available"
            message = "The provider successfully returned recent candles."
            ttl = SUCCESS_TTL_SECONDS

    except HTTPException as error:
        status, ttl = _classify_provider_error(error)
        message = (
            "Availability could not be confirmed. "
            "Check the provider response and API plan."
        )

    except Exception:
        status = "unknown"
        ttl = UNKNOWN_FAILURE_TTL_SECONDS
        message = "Availability could not be confirmed."

    return _write_cache(
        symbol,
        {
            "symbol": symbol,
            "status": status,
            "checked_at": _utc_now(),
            "message": message,
        },
        ttl,
    )


def get_cached_availability(symbol: str) -> dict | None:
    """Read availability without making a provider request."""

    return _read_cache(symbol)


def clear_availability_cache() -> None:
    """Clear cached results, primarily for automated tests."""

    with _cache_lock:
        _cache.clear()
        _cache_expiry.clear()
