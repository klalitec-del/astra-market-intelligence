from app.analysis.trade_setups import generate_trade_setup
from app.analysis.support_resistance import analyze_support_resistance

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator

from app.analysis.market_structure import analyze_structure
from app.analysis.multi_timeframe import analyze_multiple_timeframes
from app.data.availability import get_instrument_availability
from app.data.twelve_data import SUPPORTED_SYMBOLS, fetch_candles
from app.backtesting.deriv_instruments import create_deriv_mt5_registry

app = FastAPI(
    title="Astra Market Intelligence",
    description="Forex and commodities market analysis API.",
    version="1.0.0",
)
DERIV_MT5_REGISTRY = create_deriv_mt5_registry()

# CORS configuration for the React frontend.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


TIMEFRAMES = {"M15", "H1", "H4", "1D"}

TIMEFRAME_MINUTES = {
    "M15": 15,
    "H1": 60,
    "H4": 240,
    "1D": 1440,
}

LIVE_TIMEFRAME_MAPPING = {
    "1D": "1D",
    "4H": "H4",
    "1H": "H1",
    "15M": "M15",
}


class Candle(BaseModel):
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_ohlc_prices(self):
        if self.high < max(self.open, self.close, self.low):
            raise ValueError(
                "High must be greater than or equal to open, close, and low."
            )

        if self.low > min(self.open, self.close, self.high):
            raise ValueError(
                "Low must be less than or equal to open, close, and high."
            )

        return self


class StructureAnalysisRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    timeframe: str
    candles: list[Candle] = Field(min_length=1)

class SupportResistanceAnalysisRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    timeframe: str
    candles: list[Candle] = Field(min_length=1)
    tolerance_pct: float = Field(default=0.001, gt=0, lt=1)
    left_bars: int = Field(default=2, ge=1)
    right_bars: int = Field(default=2, ge=1)




class MultiTimeframeAnalysisRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    timeframe_data: dict[str, list[Candle]]


class TradeSetupAnalysisRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    timeframe_data: dict[str, list[Candle]]

    min_risk_reward: float = Field(default=2.0, gt=0)
    zone_proximity_pct: float = Field(default=0.002, gt=0, lt=1)
    stop_buffer_pct: float = Field(default=0.001, gt=0, lt=1)
    tolerance_pct: float = Field(default=0.001, gt=0, lt=1)

def normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper()


def candles_to_dicts(candles: list[Candle]) -> list[dict[str, Any]]:
    return [
        candle.model_dump()
        for candle in candles
    ]


def validate_timeframe(timeframe: str) -> None:
    if timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unsupported timeframe: {timeframe}. "
                f"Supported timeframes: {sorted(TIMEFRAMES)}"
            ),
        )


def analysis_warning() -> str:
    return (
        "This analysis provides technical observations, "
        "not trade recommendations or validated predictions."
    )


# ---------------------------------------------------------
# HEALTH CHECK
# ---------------------------------------------------------

@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "application": "Astra Market Intelligence",
    }


# ---------------------------------------------------------
# DEMO MARKET DATA
# ---------------------------------------------------------

@app.get("/api/demo/candles")
def get_demo_candles(
    count: int = Query(default=120, ge=30, le=500),
    timeframe: str = Query(default="M15"),
):
    validate_timeframe(timeframe)

    interval = TIMEFRAME_MINUTES[timeframe]

    now = datetime.now(timezone.utc)
    candles = []

    price = 1.1000

    for index in range(count):
        timestamp = now - timedelta(
            minutes=interval * (count - index)
        )

        movement = (
            0.0003 if index % 3 == 0
            else -0.00015 if index % 3 == 1
            else 0.0001
        )

        open_price = price
        close_price = price + movement

        candles.append({
            "timestamp": timestamp.isoformat(),
            "open": round(open_price, 6),
            "high": round(
                max(open_price, close_price) + 0.0002,
                6,
            ),
            "low": round(
                min(open_price, close_price) - 0.0002,
                6,
            ),
            "close": round(close_price, 6),
            "volume": 100,
        })

        price = close_price

    return {
        "symbol": "DEMO_EURUSD",
        "timeframe": timeframe,
        "data_source": "SIMULATED_DEMO_NOT_MARKET_DATA",
        "warning": (
            "This is fictional simulated data for development "
            "and testing. It is not real market data."
        ),
        "candles": candles,
    }


# ---------------------------------------------------------
# CLIENT-SUPPLIED SINGLE-TIMEFRAME ANALYSIS
# ---------------------------------------------------------

@app.post("/api/analyze/structure")
def analyze_client_structure(
    request: StructureAnalysisRequest,
):
    symbol = normalize_symbol(request.symbol)
    timeframe = request.timeframe.upper()

    validate_timeframe(timeframe)

    candles = candles_to_dicts(request.candles)

    try:
        result = analyze_structure(candles)

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "data_source": "CLIENT_SUPPLIED",
        "analysis_status": "completed",
        "warning": analysis_warning(),
        **result,
    }

# ---------------------------------------------------------
# CLIENT-SUPPLIED SUPPORT AND RESISTANCE ANALYSIS
# ---------------------------------------------------------

@app.post("/api/analyze/support-resistance")
def analyze_client_support_resistance(
    request: SupportResistanceAnalysisRequest,
):
    symbol = normalize_symbol(request.symbol)
    timeframe = request.timeframe.upper()

    validate_timeframe(timeframe)

    candles = candles_to_dicts(request.candles)

    try:
        result = analyze_support_resistance(
            candles,
            tolerance_pct=request.tolerance_pct,
            left_bars=request.left_bars,
            right_bars=request.right_bars,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "data_source": "CLIENT_SUPPLIED",
        "analysis_status": "completed",
        "warning": analysis_warning(),
        **result,
    }

# ---------------------------------------------------------
# CLIENT-SUPPLIED MULTI-TIMEFRAME ANALYSIS
# ---------------------------------------------------------

@app.post("/api/analyze/multi-timeframe")
def analyze_client_multi_timeframe(
    request: MultiTimeframeAnalysisRequest,
):
    symbol = normalize_symbol(request.symbol)

    required_timeframes = {"1D", "4H", "1H", "15M"}
    supplied_timeframes = set(request.timeframe_data)

    if supplied_timeframes != required_timeframes:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Exactly four supported timeframes are required.",
                "required": sorted(required_timeframes),
                "supplied": sorted(supplied_timeframes),
            },
        )

    timeframe_data = {
        timeframe: candles_to_dicts(candles)
        for timeframe, candles in request.timeframe_data.items()
    }

    try:
        result = analyze_multiple_timeframes(timeframe_data)

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return {
        "symbol": symbol,
        "data_source": "CLIENT_SUPPLIED",
        "analysis_status": "completed",
        "warning": analysis_warning(),
        **result,
    }


# ---------------------------------------------------------
# CLIENT-SUPPLIED TRADE SETUP ANALYSIS
# ---------------------------------------------------------

@app.post("/api/analyze/trade-setup")
def analyze_client_trade_setup(
    request: TradeSetupAnalysisRequest,
):
    symbol = normalize_symbol(request.symbol)

    required_timeframes = {"1D", "4H", "1H", "15M"}
    supplied_timeframes = set(request.timeframe_data)

    if supplied_timeframes != required_timeframes:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Exactly four supported timeframes are required.",
                "required": sorted(required_timeframes),
                "supplied": sorted(supplied_timeframes),
            },
        )

    timeframe_data = {
        timeframe: candles_to_dicts(candles)
        for timeframe, candles in request.timeframe_data.items()
    }

    try:
        # 1. Analyse market structure across all timeframes.
        multi_timeframe_result = analyze_multiple_timeframes(
            timeframe_data
        )

        # 2. Detect support and resistance on the 15M timeframe.
        support_resistance_result = analyze_support_resistance(
            timeframe_data["15M"],
            tolerance_pct=request.tolerance_pct,
        )

        # 3. Use the latest 15M closing price.
        current_price = timeframe_data["15M"][-1]["close"]

        # 4. Generate a potential trade setup.
        trade_setup_result = generate_trade_setup(
            multi_timeframe_analysis=multi_timeframe_result,
            support_resistance_analysis=support_resistance_result,
            current_price=current_price,
            min_risk_reward=request.min_risk_reward,
            zone_proximity_pct=request.zone_proximity_pct,
            stop_buffer_pct=request.stop_buffer_pct,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return {
        "symbol": symbol,
        "data_source": "CLIENT_SUPPLIED",
        "analysis_status": "completed",
        "warning": (
            analysis_warning()
            + " Trade setups are rule-based candidates, "
            "not validated or guaranteed trading signals."
        ),
        "current_price": current_price,
        "multi_timeframe_analysis": multi_timeframe_result,
        "support_resistance_analysis": support_resistance_result,
        "trade_setup_analysis": trade_setup_result,
    }



# ---------------------------------------------------------
# MARKET INSTRUMENTS
# ---------------------------------------------------------

@app.get("/api/market/instruments")
def get_market_instruments():
    return {
        "instruments": sorted(SUPPORTED_SYMBOLS),
        "count": len(SUPPORTED_SYMBOLS),
        "data_source": "TWELVE_DATA_CANDIDATE_INSTRUMENT_LIST",
        "warning": (
            "Listed instruments are candidates only. "
            "Actual provider access depends on symbol availability "
            "and your Twelve Data API plan."
        ),
    }


# ---------------------------------------------------------
# BACKTESTING INSTRUMENTS
# ---------------------------------------------------------

@app.get("/api/backtesting/instruments")
def get_backtesting_instruments():
    instruments = []

    for symbol in DERIV_MT5_REGISTRY.list_symbols():
        instrument = DERIV_MT5_REGISTRY.get(symbol)

        instruments.append({
            # Identification
            "symbol": instrument.symbol,
            "asset_class": instrument.asset_class,

            # Contract specifications
            "contract_size": instrument.contract_size,
            "tick_size": instrument.tick_size,
            "tick_size_verified": False,
            "price_precision": instrument.price_precision,
            "min_quantity": instrument.min_quantity,
            "max_quantity": instrument.max_quantity,
            "quantity_step": instrument.quantity_step,
            "volume_limit": instrument.volume_limit,

            # Currency specifications
            "profit_currency": instrument.profit_currency,
            "margin_currency": instrument.margin_currency,

            # Spread and swap specifications
            "spread_type": instrument.spread_type,
            "swap_type": instrument.swap_type,
            "swap_long": instrument.swap_long,
            "swap_short": instrument.swap_short,
            "triple_swap_day": instrument.triple_swap_day,
            "swap_multipliers": dict(instrument.swap_multipliers),

            # Execution specifications
            "stops_level": instrument.stops_level,
            "execution_mode": instrument.execution_mode,
            "gtc_mode": instrument.gtc_mode,
            "order_types": list(instrument.order_types),

            # Trading sessions
            "trading_sessions": [
                {
                    "day": session.day,
                    "quote_sessions": [
                        {
                            "start": start,
                            "end": end,
                        }
                        for start, end in session.quote_sessions
                    ],
                    "trade_sessions": [
                        {
                            "start": start,
                            "end": end,
                        }
                        for start, end in session.trade_sessions
                    ],
                }
                for session in instrument.trading_sessions
            ],

            # Additional specifications
            "tick_value": instrument.tick_value,
        })

    return {
        "broker": DERIV_MT5_REGISTRY.broker_name,
        "account_type": "MT5 Standard",
        "account_currency": "USD",
        "count": len(instruments),
        "instruments": instruments,
        "metadata_status": {
            "tick_size_verified": False,
            "tick_value_verified": False,
            "server_timezone_verified": False,
        },
        "warning": (
            "Tick sizes are provisional and require verification "
            "against the broker's current contract specifications. "
            "The broker server timezone has not yet been verified. "
            "Trading session times are preserved as supplied. "
            "Not all execution costs and trading constraints are "
            "currently implemented in the backtesting engine."
        ),
    }

# ---------------------------------------------------------
# LIVE MARKET CANDLES
# ---------------------------------------------------------
@app.get("/api/market/candles")
def get_live_market_candles(
    symbol: str = Query(
        default="EUR/USD",
        min_length=1,
        max_length=40,
    ),
    timeframe: str = Query(default="M15"),
    count: int = Query(default=120, ge=30, le=500),
    refresh: bool = Query(default=False),
):
    symbol = normalize_symbol(symbol)
    timeframe = timeframe.upper()

    validate_timeframe(timeframe)

    try:
        if refresh:
            market_data = fetch_candles(
                symbol=symbol,
                timeframe=timeframe,
                count=count,
                force_refresh=True,
            )
        else:
            market_data = fetch_candles(
                symbol=symbol,
                timeframe=timeframe,
                count=count,
            )

    except HTTPException:
        raise

    return {
        **market_data,
        "symbol": symbol,
        "timeframe": timeframe,
        "refresh_requested": refresh,
    }


# ---------------------------------------------------------
# INSTRUMENT AVAILABILITY
# ---------------------------------------------------------

@app.get("/api/market/instrument-availability")
def check_instrument_availability(
    symbol: str = Query(
        default="EUR/USD",
        min_length=1,
        max_length=40,
    ),
):
    return get_instrument_availability(symbol)


# ---------------------------------------------------------
# LIVE MULTI-TIMEFRAME ANALYSIS
# ---------------------------------------------------------

@app.get("/api/market/analyze/multi-timeframe")
def analyze_live_multi_timeframe_market(
    symbol: str = Query(
        default="EUR/USD",
        min_length=1,
        max_length=40,
    ),
    count: int = Query(
        default=120,
        ge=30,
        le=500,
    ),
    refresh: bool = Query(
        default=False,
        description="Force fresh market data instead of using cached candles.",
    ),
):
    """
    Fetch market candles for four timeframes
    and perform multi-timeframe structural analysis.
    """

    symbol = normalize_symbol(symbol)

    timeframe_data = {}
    candle_counts = {}
    cache_metadata = {}

    # Fetch all four timeframes.
    for analysis_timeframe, provider_timeframe in (
        LIVE_TIMEFRAME_MAPPING.items()
    ):
        try:
            if refresh:
                market_data = fetch_candles(
                    symbol=symbol,
                    timeframe=provider_timeframe,
                    count=count,
                    force_refresh=True,
                )
            else:
                market_data = fetch_candles(
                    symbol=symbol,
                    timeframe=provider_timeframe,
                    count=count,
                )

        except HTTPException:
            raise

        candles = market_data["candles"]

        timeframe_data[analysis_timeframe] = candles
        candle_counts[analysis_timeframe] = len(candles)

        cache_metadata[analysis_timeframe] = {
            "data_source": market_data.get(
                "data_source",
                "TWELVE_DATA",
            ),
            "cache_hit": market_data.get("cache_hit", False),
            "cached_at": market_data.get("cached_at"),
            "cache_age_seconds": market_data.get(
                "cache_age_seconds"
            ),
            "stale": market_data.get("stale", False),
        }

    # Analyse only after all four timeframes have been fetched.
    try:
        result = analyze_multiple_timeframes(timeframe_data)

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    all_cached = all(
        item["cache_hit"] and not item["stale"]
        for item in cache_metadata.values()
    )

    any_stale = any(
        item["stale"]
        for item in cache_metadata.values()
    )

    any_cached = any(
        item["cache_hit"]
        for item in cache_metadata.values()
    )

    if any_stale:
        data_source = "TWELVE_DATA_CACHE_STALE"
    elif all_cached:
        data_source = "TWELVE_DATA_CACHE"
    elif any_cached:
        data_source = "TWELVE_DATA_MIXED"
    else:
        data_source = "TWELVE_DATA"

    return {
        "symbol": symbol,
        "data_source": data_source,
        "cache_metadata": cache_metadata,
        "refresh_requested": refresh,
        "analysis_status": "completed",
        "candles_fetched": candle_counts,
        "warning": (
            analysis_warning()
            + " Twelve Data prices may differ from your "
            "broker's prices."
        ),
        **result,
    }


# ---------------------------------------------------------
# LIVE MARKET TRADE SETUP ANALYSIS
# ---------------------------------------------------------

@app.get("/api/market/analyze/trade-setup")
def analyze_live_trade_setup(
    symbol: str = Query(
        default="EUR/USD",
        min_length=1,
        max_length=40,
    ),
    count: int = Query(
        default=120,
        ge=30,
        le=500,
    ),
    refresh: bool = Query(
        default=False,
        description="Force fresh market data instead of using cached candles.",
    ),
    min_risk_reward: float = Query(default=2.0, gt=0),
    zone_proximity_pct: float = Query(default=0.002, gt=0, lt=1),
    stop_buffer_pct: float = Query(default=0.001, gt=0, lt=1),
    tolerance_pct: float = Query(default=0.001, gt=0, lt=1),
):
    """
    Fetch candles for four timeframes, analyse market structure
    and support/resistance, then generate a potential trade setup.
    """

    symbol = normalize_symbol(symbol)

    timeframe_data = {}
    candle_counts = {}
    cache_metadata = {}

    # Fetch all four timeframes using the existing provider and cache.
    for analysis_timeframe, provider_timeframe in (
        LIVE_TIMEFRAME_MAPPING.items()
    ):
        market_data = fetch_candles(
            symbol=symbol,
            timeframe=provider_timeframe,
            count=count,
            force_refresh=refresh,
        )

        candles = market_data["candles"]
        timeframe_data[analysis_timeframe] = candles
        candle_counts[analysis_timeframe] = len(candles)

        cache_metadata[analysis_timeframe] = {
            "data_source": market_data.get("data_source", "TWELVE_DATA"),
            "cache_hit": market_data.get("cache_hit", False),
            "cached_at": market_data.get("cached_at"),
            "cache_age_seconds": market_data.get("cache_age_seconds"),
            "stale": market_data.get("stale", False),
        }

    # Analyse only after all four timeframes have been fetched.
    try:
        multi_timeframe_result = analyze_multiple_timeframes(timeframe_data)

        support_resistance_result = analyze_support_resistance(
            timeframe_data["15M"],
            tolerance_pct=tolerance_pct,
        )

        current_price = timeframe_data["15M"][-1]["close"]

        trade_setup_result = generate_trade_setup(
            multi_timeframe_analysis=multi_timeframe_result,
            support_resistance_analysis=support_resistance_result,
            current_price=current_price,
            min_risk_reward=min_risk_reward,
            zone_proximity_pct=zone_proximity_pct,
            stop_buffer_pct=stop_buffer_pct,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    all_cached = all(
        item["cache_hit"] and not item["stale"]
        for item in cache_metadata.values()
    )
    any_stale = any(
        item["stale"]
        for item in cache_metadata.values()
    )
    any_cached = any(
        item["cache_hit"]
        for item in cache_metadata.values()
    )

    if any_stale:
        data_source = "TWELVE_DATA_CACHE_STALE"
    elif all_cached:
        data_source = "TWELVE_DATA_CACHE"
    elif any_cached:
        data_source = "TWELVE_DATA_MIXED"
    else:
        data_source = "TWELVE_DATA"

    return {
        "symbol": symbol,
        "data_source": data_source,
        "cache_metadata": cache_metadata,
        "refresh_requested": refresh,
        "analysis_status": "completed",
        "candles_fetched": candle_counts,
        "current_price": current_price,
        "warning": (
            analysis_warning()
            + " Twelve Data prices may differ from your broker's prices. "
            + "Trade setups are rule-based candidates, "
            + "not validated or guaranteed trading signals."
        ),
        "multi_timeframe_analysis": multi_timeframe_result,
        "support_resistance_analysis": support_resistance_result,
        "trade_setup_analysis": trade_setup_result,
    }
