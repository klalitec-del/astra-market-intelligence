import { useEffect, useState } from 'react'
import MarketChart from './components/MarketChart'
import MarketStructureDashboard from './components/MarketStructureDashboard'
import MultiTimeframeDashboard, { type MultiTimeframeAnalysis } from './components/MultiTimeframeDashboard'
import './App.css'

const API_BASE = 'http://127.0.0.1:8000'

const INSTRUMENTS = {
  Forex: [
    { symbol: 'EUR/USD', label: 'EUR/USD — Euro / US Dollar' },
    { symbol: 'GBP/USD', label: 'GBP/USD — British Pound / US Dollar' },
    { symbol: 'USD/JPY', label: 'USD/JPY — US Dollar / Japanese Yen' },
    { symbol: 'AUD/USD', label: 'AUD/USD — Australian Dollar / US Dollar' },
    { symbol: 'USD/CAD', label: 'USD/CAD — US Dollar / Canadian Dollar' },
    { symbol: 'EUR/GBP', label: 'EUR/GBP — Euro / British Pound' },
    { symbol: 'NZD/USD', label: 'NZD/USD — New Zealand Dollar / US Dollar' },
    { symbol: 'USD/CHF', label: 'USD/CHF — US Dollar / Swiss Franc' },
    { symbol: 'EUR/JPY', label: 'EUR/JPY — Euro / Japanese Yen' },
    { symbol: 'GBP/JPY', label: 'GBP/JPY — British Pound / Japanese Yen' },
  ],
  Commodities: [
    { symbol: 'XAU/USD', label: 'Gold — XAU/USD' },
    { symbol: 'XAG/USD', label: 'Silver — XAG/USD' },
    { symbol: 'XPT/USD', label: 'Platinum — XPT/USD' },
    { symbol: 'XPD/USD', label: 'Palladium — XPD/USD' },
    { symbol: 'WTI', label: 'Crude Oil — WTI' },
    { symbol: 'BRENT', label: 'Brent Crude Oil' },
    { symbol: 'NATGAS', label: 'Natural Gas' },
  ],
  Crypto: [
    { symbol: 'BTC/USD', label: 'Bitcoin — BTC/USD' },
    { symbol: 'ETH/USD', label: 'Ethereum — ETH/USD' },
    { symbol: 'SOL/USD', label: 'Solana — SOL/USD' },
    { symbol: 'XRP/USD', label: 'XRP — XRP/USD' },
    { symbol: 'LTC/USD', label: 'Litecoin — LTC/USD' },
  ],
  Indices: [
    { symbol: 'SPX', label: 'S&P 500' },
    { symbol: 'NDX', label: 'Nasdaq 100' },
    { symbol: 'DJI', label: 'Dow Jones Industrial Average' },
    { symbol: 'DAX', label: 'DAX' },
    { symbol: 'FTSE', label: 'FTSE 100' },
  ],
  Stocks: [
    { symbol: 'AAPL', label: 'Apple — AAPL' },
    { symbol: 'MSFT', label: 'Microsoft — MSFT' },
    { symbol: 'NVDA', label: 'NVIDIA — NVDA' },
    { symbol: 'AMZN', label: 'Amazon — AMZN' },
    { symbol: 'TSLA', label: 'Tesla — TSLA' },
  ],
} as const

type InstrumentCategory = keyof typeof INSTRUMENTS

type Candle = {
  timestamp: string
  open: number
  high: number
  low: number
  close: number
  volume?: number | null
}

type MarketDataResponse = {
  symbol: string
  timeframe: string
  data_source: string
  warning: string
  candles: Candle[]
}

type StructureEvent = {
  type: string
  direction?: string
  timestamp: string
  price: number
  level: number
  level_timestamp?: string
  confirmation?: string
  explanation: string
}

type AnalysisResult = {
  swings: {
    type: string
    timestamp: string
    price: number
  }[]
  symbol: string
  timeframe: string
  data_source: string
  analysis_status: string
  candles_analyzed: number
  current_structural_direction: string
  market_structure_classification:
    | 'bullish'
    | 'bearish'
    | 'mixed'
    | 'insufficient'
  structure_details: {
    previous_swing_high: number | null
    latest_swing_high: number | null
    highs_direction: string
    previous_swing_low: number | null
    latest_swing_low: number | null
    lows_direction: string
    explanation: string
  }
  events: StructureEvent[]
  liquidity_levels: {
    type: string
    timestamp: string
    price: number
    status: string
  }[]
}

/**
 * Extracts useful error information from FastAPI responses.
 * Handles both string errors and Pydantic validation errors.
 */
async function getErrorDetail(
  response: Response,
): Promise<string> {
  try {
    const body: unknown = await response.json()

    if (
      typeof body === 'object' &&
      body !== null &&
      'detail' in body
    ) {
      const detail = body.detail

      if (typeof detail === 'string') {
        return detail
      }

      if (Array.isArray(detail)) {
        return detail
          .map((item) => {
            if (
              typeof item === 'object' &&
              item !== null &&
              'msg' in item &&
              typeof item.msg === 'string'
            ) {
              const location =
                'loc' in item && Array.isArray(item.loc)
                  ? item.loc.join('.')
                  : 'request'

              return `${location}: ${item.msg}`
            }

            return JSON.stringify(item)
          })
          .join('; ')
      }

      return JSON.stringify(detail)
    }
  } catch {
    // The server did not return a readable JSON error body.
  }

  return ''
}

/**
 * Display precision is a UI convention, not a statement about
 * the broker's actual tick size or instrument contract specifications.
 */
function getPricePrecision(symbol: string): number {
  if (symbol.endsWith('JPY') && symbol.includes('/')) {
    return 3
  }

  const forexSymbols = [
    'EUR/USD',
    'GBP/USD',
    'AUD/USD',
    'USD/CAD',
    'EUR/GBP',
    'NZD/USD',
    'USD/CHF',
  ]

  if (forexSymbols.includes(symbol)) {
    return 5
  }

  if (symbol === 'XAU/USD' || symbol === 'XAG/USD') {
    return 2
  }

  return 2
}

function formatPrice(
  value: number | null | undefined,
  symbol: string,
): string {
  if (value == null || !Number.isFinite(value)) {
    return '—'
  }

  return value.toFixed(getPricePrecision(symbol))
}

function App() {
  const [timeframe, setTimeframe] = useState('M15')

  const [category, setCategory] =
    useState<InstrumentCategory>('Forex')

  const [selectedSymbol, setSelectedSymbol] =
    useState<string>('EUR/USD')

  const [candles, setCandles] = useState<Candle[]>([])
  const [dataSource, setDataSource] = useState('')
  const [dataWarning, setDataWarning] = useState('')

  const [analysis, setAnalysis] =
    useState<AnalysisResult | null>(null)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [multiTimeframeAnalysis, setMultiTimeframeAnalysis] =
    useState<MultiTimeframeAnalysis | null>(null)
  const [multiTimeframeLoading, setMultiTimeframeLoading] =
    useState(false)
  const [multiTimeframeError, setMultiTimeframeError] = useState('')

  const [selectedEvent, setSelectedEvent] =
    useState<StructureEvent | null>(null)

  async function loadMarketData(
    selectedTimeframe: string,
    symbol: string = selectedSymbol,
  ) {
    setLoading(true)
    setError('')
    setCandles([])
    setDataSource('')
    setDataWarning('')
    setAnalysis(null)
    setSelectedEvent(null)

    try {
      const query = new URLSearchParams({
        count: '120',
        timeframe: selectedTimeframe,
        symbol,
      })

      const response = await fetch(
        `${API_BASE}/api/market/candles?${query.toString()}`,
      )

      if (!response.ok) {
        const detail = await getErrorDetail(response)

        throw new Error(
          `Could not load ${symbol}. HTTP ${response.status}.${detail ? ` ${detail}` : ''}`,
        )
      }

      const data: MarketDataResponse = await response.json()

      if (data.symbol !== symbol) {
        throw new Error(
          `Requested ${symbol}, but the provider returned ${data.symbol}.`,
        )
      }

      if (data.timeframe !== selectedTimeframe) {
        throw new Error(
          `Requested ${selectedTimeframe}, but the provider returned ${data.timeframe}.`,
        )
      }

      if (!data.data_source) {
        throw new Error(
          'The provider did not identify its data source.',
        )
      }

      if (
        !Array.isArray(data.candles) ||
        data.candles.length < 10
      ) {
        throw new Error(
          'The provider returned too few candles.',
        )
      }

      // Normalize missing or null volume values.
      // The backend expects a number, not null.
      const loadedCandles: Candle[] = data.candles.map(
        (candle) => ({
          ...candle,
          volume: candle.volume ?? 0,
        }),
      )

      let previousTimestamp = -Infinity

      for (const candle of loadedCandles) {
        const timestamp = Date.parse(candle.timestamp)

        if (
          !Number.isFinite(timestamp) ||
          timestamp <= previousTimestamp
        ) {
          throw new Error(
            'Market candles contain invalid or unordered timestamps.',
          )
        }

        previousTimestamp = timestamp

        const prices = [
          candle.open,
          candle.high,
          candle.low,
          candle.close,
        ]

        if (
          !prices.every(
            (price) =>
              Number.isFinite(price) && price > 0,
          )
        ) {
          throw new Error(
            'Market data contains invalid prices.',
          )
        }

        if (
          candle.high <
            Math.max(
              candle.open,
              candle.close,
              candle.low,
            ) ||
          candle.low >
            Math.min(
              candle.open,
              candle.close,
              candle.high,
            )
        ) {
          throw new Error(
            'Market data contains invalid OHLC values.',
          )
        }
      }

      // Save valid market data immediately.
      // This means the dashboard can retain the candles
      // even if structural analysis subsequently fails.
      setCandles(loadedCandles)
      setDataSource(data.data_source)
      setDataWarning(data.warning || '')

      // Structural analysis is handled separately.
      // An analysis failure should not erase valid market data.
      try {
        const analysisResponse = await fetch(
          `${API_BASE}/api/analyze/structure`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
            },
            body: JSON.stringify({
              symbol: data.symbol,
              timeframe: selectedTimeframe,
              candles: loadedCandles,
            }),
          },
        )

        if (!analysisResponse.ok) {
          const detail = await getErrorDetail(
            analysisResponse,
          )

          throw new Error(
            `HTTP ${analysisResponse.status}.${detail ? ` ${detail}` : ''}`,
          )
        }

        const analysisData: AnalysisResult =
          await analysisResponse.json()

        if (
          analysisData.symbol !== data.symbol ||
          analysisData.timeframe !== selectedTimeframe
        ) {
          throw new Error(
            'The analysis response does not match the selected instrument and timeframe.',
          )
        }

        setAnalysis(analysisData)
      } catch (analysisError) {
        setAnalysis(null)

        setError(
          analysisError instanceof Error
            ? `Market data loaded successfully, but structural analysis failed: ${analysisError.message}`
            : 'Market data loaded successfully, but an unexpected structural analysis error occurred.',
        )
      }
    } catch (err) {
      // This outer catch handles market-data failures.
      setCandles([])
      setDataSource('')
      setDataWarning('')
      setAnalysis(null)

      setError(
        err instanceof Error
          ? err.message
          : 'An unexpected error occurred.',
      )
    } finally {
      setLoading(false)
    }
  }

  async function loadMultiTimeframeAnalysis(
    symbol: string = selectedSymbol,
  ) {
    setMultiTimeframeLoading(true)
    setMultiTimeframeError("")
    setMultiTimeframeAnalysis(null)

    try {
      const query = new URLSearchParams({
        count: "120",
        symbol,
      })

      const response = await fetch(
        API_BASE + "/api/market/analyze/multi-timeframe?" + query.toString(),
      )

      if (!response.ok) {
        const detail = await getErrorDetail(response)
        throw new Error(
          "HTTP " + response.status + "." + (detail ? " " + detail : ""),
        )
      }

      const data = await response.json() as MultiTimeframeAnalysis & {
        analysis_status?: string
      }

      if (data.symbol !== symbol) {
        throw new Error(
          "Requested " + symbol + ", but the endpoint returned " + data.symbol + ".",
        )
      }

      if (data.analysis_status !== "completed") {
        throw new Error("The multi-timeframe analysis did not complete.")
      }

      setMultiTimeframeAnalysis(data)
    } catch (err) {
      setMultiTimeframeAnalysis(null)
      setMultiTimeframeError(
        err instanceof Error
          ? err.message
          : "An unexpected multi-timeframe analysis error occurred.",
      )
    } finally {
      setMultiTimeframeLoading(false)
    }
  }

  useEffect(() => {
    void loadMarketData(timeframe, selectedSymbol)

    // loadMarketData intentionally runs when the selected market changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [timeframe, selectedSymbol])

  useEffect(() => {
    void loadMultiTimeframeAnalysis(selectedSymbol)

    // loadMultiTimeframeAnalysis intentionally runs when the selected market changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedSymbol])

  function changeCategory(value: string) {
    if (!Object.hasOwn(INSTRUMENTS, value)) return

    const nextCategory = value as InstrumentCategory

    setCategory(nextCategory)

    setSelectedSymbol(
      INSTRUMENTS[nextCategory][0].symbol,
    )
  }

  const bullishEvents =
    analysis?.events.filter(
      (event) => event.direction === 'bullish',
    ).length ?? 0

  const bearishEvents =
    analysis?.events.filter(
      (event) => event.direction === 'bearish',
    ).length ?? 0

  const sweeps =
    analysis?.events.filter(
      (event) => event.type === 'liquidity_sweep',
    ).length ?? 0

  const latestCandle = candles.at(-1)

  const latestCandleTime = latestCandle
    ? new Date(latestCandle.timestamp).toLocaleString()
    : 'Unavailable'

  return (
    <div className="min-h-screen bg-[#090d16] text-slate-100">
      <header className="border-b border-slate-800 bg-[#0d1320]">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.3em] text-cyan-400">
              Astra
            </p>

            <h1 className="mt-1 text-xl font-bold">
              Market Intelligence
            </h1>
          </div>

          <div
            className={`flex items-center gap-2 rounded-full border px-3 py-2 text-xs ${
              dataSource
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                dataSource
                  ? 'bg-emerald-400'
                  : 'bg-amber-400'
              }`}
            />

            {loading
              ? 'LOADING DATA'
              : dataSource || 'DATA UNAVAILABLE'}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-5 py-8">
        <section className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
          <div>
            <p className="text-sm text-slate-400">
              MARKET OVERVIEW
            </p>

            <h2 className="mt-2 text-3xl font-bold">
              {selectedSymbol}
            </h2>

            <p className="mt-2 text-sm text-slate-400">
              Market structure and liquidity analysis
            </p>
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label
                htmlFor="asset-category"
                className="mb-2 block text-xs font-medium text-slate-400"
              >
                Asset category
              </label>

              <select
                id="asset-category"
                value={category}
                onChange={(event) =>
                  changeCategory(event.target.value)
                }
                disabled={loading}
                className="min-h-11 rounded-lg border border-slate-700 bg-[#0d1320] px-3 text-sm text-slate-100 outline-none focus:border-cyan-400 disabled:opacity-60"
              >
                {Object.keys(INSTRUMENTS).map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="instrument"
                className="mb-2 block text-xs font-medium text-slate-400"
              >
                Instrument
              </label>

              <select
                id="instrument"
                value={selectedSymbol}
                onChange={(event) =>
                  setSelectedSymbol(event.target.value)
                }
                disabled={loading}
                className="min-h-11 w-full rounded-lg border border-slate-700 bg-[#0d1320] px-3 text-sm text-slate-100 outline-none focus:border-cyan-400 disabled:opacity-60 sm:min-w-64"
              >
                {INSTRUMENTS[category].map((instrument) => (
                  <option
                    key={instrument.symbol}
                    value={instrument.symbol}
                  >
                    {instrument.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex gap-2">
              {['M15', 'H1', 'H4'].map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => setTimeframe(item)}
                  aria-pressed={timeframe === item}
                  disabled={loading}
                  className={`min-h-11 rounded-lg border px-4 text-sm font-medium transition disabled:opacity-50 ${
                    timeframe === item
                      ? 'border-cyan-400 bg-cyan-400/10 text-cyan-300'
                      : 'border-slate-700 text-slate-400 hover:border-slate-500'
                  }`}
                >
                  {item}
                </button>
              ))}

              <button
                type="button"
                disabled={loading}
                onClick={() =>
                  void loadMarketData(
                    timeframe,
                    selectedSymbol,
                  )
                }
                className="min-h-11 rounded-lg bg-cyan-500 px-4 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? 'Loading...' : 'Refresh'}
              </button>
            </div>
          </div>
        </section>

        <section
          className={`rounded-xl border p-4 text-sm ${
            dataSource
              ? 'border-cyan-500/30 bg-cyan-500/5 text-cyan-200'
              : 'border-amber-500/30 bg-amber-500/5 text-amber-200'
          }`}
        >
          <p className="font-semibold">
            Instrument: {selectedSymbol}
          </p>

          <p className="mt-1">
            Data source: {dataSource || 'Not connected'}
          </p>

          <p className="mt-1">
            {dataWarning ||
              'Waiting for the market-data provider to respond.'}
          </p>

          <p className="mt-2 text-xs leading-5 opacity-80">
            The latest candle timestamp is shown below. Data freshness
            and agreement with your broker have not been independently
            verified. Some instruments may not be available through
            the current data provider or subscription. This application
            does not provide validated trading signals.
          </p>
        </section>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300"
          >
            <p className="font-semibold">
              Dashboard warning
            </p>

            <p className="mt-1">{error}</p>
          </div>
        )}

        {loading && (
          <p role="status" className="text-sm text-cyan-300">
            Loading {selectedSymbol} candles and analysing market structure...
          </p>
        )}

        <MultiTimeframeDashboard
          analysis={multiTimeframeAnalysis}
          loading={multiTimeframeLoading}
          error={multiTimeframeError}
        />

        {analysis && (
          <MarketStructureDashboard
            classification={
              analysis.market_structure_classification
            }
            structuralDirection={
              analysis.current_structural_direction
            }
            details={analysis.structure_details}
            candlesAnalyzed={analysis.candles_analyzed}
            timeframe={analysis.timeframe}
            marketDataSource={dataSource}
            analysisInputSource={analysis.data_source}
            analysisStatus={analysis.analysis_status}
          />
        )}

        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <MetricCard
            title="Candles Analysed"
            value={analysis?.candles_analyzed ?? '—'}
            description="Number of candles processed by the analysis engine"
          />

          <MetricCard
            title="Bullish Events"
            value={bullishEvents}
            description="Events classified as bullish"
          />

          <MetricCard
            title="Bearish Events"
            value={bearishEvents}
            description={`${sweeps} liquidity sweeps detected`}
          />
        </section>

        <section className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
          <div className="rounded-xl border border-slate-800 bg-[#0d1320] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-semibold">
                  {selectedSymbol} Market Chart
                </h3>

                <p className="mt-1 text-xs text-slate-500">
                  {timeframe} · {dataSource || 'No data'}
                </p>
              </div>

              <span className="text-xs text-slate-500">
                {candles.length} candles
              </span>
            </div>

            <div className="mt-4 rounded-lg border border-slate-800 bg-[#090d16] p-3">
              <p className="text-xs text-slate-500">
                Latest candle timestamp
              </p>

              <p className="mt-1 text-sm text-slate-300">
                {latestCandleTime}
              </p>
            </div>

            <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                {
                  label: 'Latest Open',
                  value: latestCandle?.open,
                },
                {
                  label: 'Latest High',
                  value: latestCandle?.high,
                },
                {
                  label: 'Latest Low',
                  value: latestCandle?.low,
                },
                {
                  label: 'Latest Close',
                  value: latestCandle?.close,
                },
              ].map((item) => (
                <div
                  key={item.label}
                  className="rounded-lg border border-slate-800 bg-[#090d16] p-3"
                >
                  <p className="text-xs text-slate-500">
                    {item.label}
                  </p>

                  <p className="mt-2 font-mono text-sm">
                    {formatPrice(
                      item.value,
                      selectedSymbol,
                    )}
                  </p>
                </div>
              ))}
            </div>

            <div className="mt-6">
              {candles.length > 0 ? (
                <MarketChart
                  candles={candles}
                  events={analysis?.events ?? []}
                  swings={analysis?.swings ?? []}
                  selectedEvent={selectedEvent}
                />
              ) : (
                <div className="flex min-h-64 items-center justify-center rounded-lg border border-slate-800 bg-[#090d16] p-6 text-center text-sm text-slate-400">
                  Waiting for market candles.
                </div>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0d1320] p-5">
            <h3 className="font-semibold">
              Analysis Summary
            </h3>

            <p className="mt-1 text-xs text-slate-500">
              Select an event to inspect it on the chart.
            </p>

            <div className="mt-5 space-y-3">
              {analysis?.events.length ? (
                analysis.events
                  .slice(-6)
                  .reverse()
                  .map((event, index) => {
                    const isSelected =
                      selectedEvent !== null &&
                      selectedEvent.timestamp ===
                        event.timestamp &&
                      selectedEvent.type === event.type &&
                      selectedEvent.level === event.level

                    return (
                      <button
                        type="button"
                        key={`${event.timestamp}-${event.type}-${index}`}
                        onClick={() =>
                          setSelectedEvent(event)
                        }
                        className={`block w-full rounded-lg border p-3 text-left transition-colors ${
                          isSelected
                            ? 'border-sky-500 bg-sky-950/30'
                            : 'border-slate-800 bg-[#090d16] hover:border-slate-600'
                        }`}
                        aria-pressed={isSelected}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold">
                            {event.type.replaceAll('_', ' ')}
                          </span>

                          <span
                            className={`text-xs ${
                              event.direction === 'bullish'
                                ? 'text-emerald-400'
                                : event.direction === 'bearish'
                                  ? 'text-rose-400'
                                  : 'text-amber-300'
                            }`}
                          >
                            {event.direction ?? 'Potential'}
                          </span>
                        </div>

                        <p className="mt-2 text-xs leading-5 text-slate-400">
                          {event.explanation}
                        </p>

                        <p className="mt-2 font-mono text-xs text-slate-500">
                          Level:{' '}
                          {formatPrice(
                            event.level,
                            selectedSymbol,
                          )}
                        </p>

                        <p className="mt-2 text-xs text-sky-400">
                          {isSelected
                            ? 'Selected'
                            : 'Click to inspect'}
                        </p>
                      </button>
                    )
                  })
              ) : (
                <p className="rounded-lg border border-slate-800 p-4 text-sm text-slate-400">
                  {loading
                    ? 'Waiting for analysis...'
                    : analysis
                      ? 'No structural events were detected.'
                      : candles.length > 0
                        ? 'Candles are available, but structural analysis has not completed.'
                        : 'No market data available.'}
                </p>
              )}
            </div>

            <div className="mt-5 border-t border-slate-800 pt-5">
              <h3 className="font-semibold">
                Event Details
              </h3>

              <p className="mt-1 text-xs text-slate-500">
                Details of the selected structural event
              </p>

              {selectedEvent ? (
                <div className="mt-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-lg font-semibold">
                      {selectedEvent.type.replaceAll('_', ' ')}
                    </h4>

                    <span className="rounded-full border border-slate-700 px-3 py-1 text-xs text-sky-300">
                      {selectedEvent.direction ??
                        'Direction unavailable'}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-lg bg-[#090d16] p-3">
                      <p className="text-xs text-slate-500">
                        Event Price
                      </p>

                      <p className="mt-1 font-mono text-sm">
                        {formatPrice(
                          selectedEvent.price,
                          selectedSymbol,
                        )}
                      </p>
                    </div>

                    <div className="rounded-lg bg-[#090d16] p-3">
                      <p className="text-xs text-slate-500">
                        Structural Level
                      </p>

                      <p className="mt-1 font-mono text-sm">
                        {formatPrice(
                          selectedEvent.level,
                          selectedSymbol,
                        )}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-lg bg-[#090d16] p-3">
                    <p className="text-xs text-slate-500">
                      Timestamp
                    </p>

                    <p className="mt-1 text-sm">
                      {new Date(
                        selectedEvent.timestamp,
                      ).toLocaleString()}
                    </p>
                  </div>

                  <div className="rounded-lg bg-[#090d16] p-3">
                    <p className="text-xs text-slate-500">
                      Explanation
                    </p>

                    <p className="mt-1 text-sm leading-6 text-slate-300">
                      {selectedEvent.explanation}
                    </p>
                  </div>

                  {selectedEvent.confirmation && (
                    <div className="rounded-lg bg-[#090d16] p-3">
                      <p className="text-xs text-slate-500">
                        Confirmation
                      </p>

                      <p className="mt-1 text-sm text-slate-300">
                        {selectedEvent.confirmation.replaceAll(
                          '_',
                          ' ',
                        )}
                      </p>
                    </div>
                  )}

                  <p className="text-xs leading-5 text-slate-500">
                    This is a structural observation from the prototype
                    engine, not a validated trading signal or a guarantee
                    of future price movement.
                  </p>
                </div>
              ) : (
                <p className="mt-4 text-sm text-slate-400">
                  Select an event above to see its details here.
                </p>
              )}
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-slate-800 bg-[#0d1320] p-5">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h3 className="font-semibold">
                Liquidity Map
              </h3>

              <p className="mt-1 text-xs text-slate-500">
                Confirmed swing levels · {selectedSymbol}
              </p>
            </div>

            <span className="text-xs text-slate-500">
              {analysis?.liquidity_levels.length ?? 0} levels
            </span>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[500px] text-left text-sm">
              <thead className="border-b border-slate-800 text-xs text-slate-500">
                <tr>
                  <th className="px-3 py-3 font-medium">
                    Level Type
                  </th>

                  <th className="px-3 py-3 font-medium">
                    Price
                  </th>

                  <th className="px-3 py-3 font-medium">
                    Status
                  </th>

                  <th className="px-3 py-3 font-medium">
                    Timestamp
                  </th>
                </tr>
              </thead>

              <tbody>
                {analysis?.liquidity_levels
                  .slice(-12)
                  .reverse()
                  .map((level, index) => (
                    <tr
                      key={`${level.timestamp}-${level.type}-${index}`}
                      className="border-b border-slate-800/60"
                    >
                      <td className="px-3 py-3">
                        {level.type.replace('_', ' ')}
                      </td>

                      <td className="px-3 py-3 font-mono">
                        {formatPrice(
                          level.price,
                          selectedSymbol,
                        )}
                      </td>

                      <td className="px-3 py-3">
                        <span
                          className={`rounded-full px-2 py-1 text-xs ${
                            level.status === 'active'
                              ? 'bg-cyan-400/10 text-cyan-300'
                              : level.status === 'swept'
                                ? 'bg-amber-400/10 text-amber-300'
                                : 'bg-slate-700/50 text-slate-400'
                          }`}
                        >
                          {level.status}
                        </span>
                      </td>

                      <td className="px-3 py-3 text-xs text-slate-500">
                        {new Date(
                          level.timestamp,
                        ).toLocaleString()}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </section>

        <footer className="border-t border-slate-800 py-5 text-xs leading-5 text-slate-500">
          Astra Market Intelligence · Development build ·
          Instrument: {selectedSymbol} ·
          Data source: {dataSource || 'Unavailable'} ·
          Not a validated trading system or a trading recommendation.
        </footer>
      </main>
    </div>
  )
}

function MetricCard({
  title,
  value,
  description,
}: {
  title: string
  value: string | number
  description: string
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-[#0d1320] p-5">
      <p className="text-sm text-slate-400">
        {title}
      </p>

      <p className="mt-3 text-2xl font-bold">
        {value}
      </p>

      <p className="mt-2 text-xs leading-5 text-slate-500">
        {description}
      </p>
    </div>
  )
}

export default App
