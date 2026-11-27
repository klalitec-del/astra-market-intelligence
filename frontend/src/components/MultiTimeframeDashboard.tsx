type StructureSnapshot = {
  current_structural_direction?: string
  current_major_structural_direction?: string
  market_structure_classification?: string
  major_market_structure_classification?: string
  swings?: unknown[]
  major_swings?: unknown[]
  events?: unknown[]
  major_events?: unknown[]
  liquidity_levels?: unknown[]
  major_liquidity_levels?: unknown[]
}

type VolatilityCurrent = {
  atr?: number | null
  atr_percentage?: number | null
  volatility_percentile?: number | null
  classification?: string | null
}

type VolatilitySnapshot = {
  atr_period?: number
  lookback?: number
  candles_analyzed?: number
  current?: VolatilityCurrent | null
}

export type MultiTimeframeAnalysis = {
  symbol: string

  timeframe_directions: Record<string, string>
  higher_timeframe_bias: string
  alignment: string
  insufficient_timeframes: string[]
  timeframe_analyses: Record<string, StructureSnapshot>

  major_timeframe_directions: Record<string, string>
  major_higher_timeframe_bias: string
  major_alignment: string
  major_insufficient_timeframes: string[]
  major_timeframe_analyses: Record<string, StructureSnapshot>

  internal_major_alignment: Record<string, string>
  volatility_analyses?: Record<string, VolatilitySnapshot>
}

type Props = {
  analysis: MultiTimeframeAnalysis | null
  loading: boolean
  error: string
}

const TIMEFRAMES = ['1D', '4H', '1H', '15M']

function label(value: string | undefined): string {
  if (!value) return 'Unavailable'

  return value
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function directionStyle(direction: string | undefined): string {
  switch (direction) {
    case 'bullish':
      return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'

    case 'bearish':
      return 'border-rose-500/30 bg-rose-500/10 text-rose-300'

    case 'neutral':
      return 'border-slate-600 bg-slate-700/30 text-slate-300'

    default:
      return 'border-amber-500/30 bg-amber-500/10 text-amber-300'
  }
}

function StatusBadge({
  value,
}: {
  value: string | undefined
}) {
  return (
    <span
      className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${directionStyle(value)}`}
    >
      {label(value)}
    </span>
  )
}

function BiasCard({
  title,
  bias,
  alignment,
}: {
  title: string
  bias: string
  alignment: string
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-[#090d16] p-4">
      <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
        {title}
      </p>

      <div className="mt-3">
        <StatusBadge value={bias} />
      </div>

      <p className="mt-4 text-xs text-slate-500">
        Lower-timeframe alignment
      </p>

      <p className="mt-1 text-sm font-medium text-slate-300">
        {label(alignment)}
      </p>
    </div>
  )
}

function countItems(
  value: unknown[] | undefined,
): number {
  return Array.isArray(value) ? value.length : 0
}

function formatMetric(value: number | null | undefined, decimals: number): string {
  return typeof value === 'number' && Number.isFinite(value)
    ? value.toFixed(decimals)
    : '—'
}

function VolatilityBadge({
  value,
}: {
  value: string | null | undefined
}) {
  const styles: Record<string, string> = {
    low: 'border-cyan-500/30 bg-cyan-500/10 text-cyan-300',
    normal: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    high: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    insufficient_data:
      'border-slate-600 bg-slate-700/30 text-slate-300',
  }

  const classification = value ?? 'insufficient_data'

  return (
    <span
      className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${
        styles[classification] ?? styles.insufficient_data
      }`}
    >
      {label(classification)}
    </span>
  )
}

export default function MultiTimeframeDashboard({
  analysis,
  loading,
  error,
}: Props) {
  if (loading && !analysis) {
    return (
      <section className="rounded-xl border border-slate-800 bg-[#0d1320] p-5">
        <h3 className="font-semibold">
          Multi-Timeframe Analysis
        </h3>

        <p role="status" className="mt-3 text-sm text-cyan-300">
          Analysing 1D, 4H, 1H and 15M market structure...
        </p>
      </section>
    )
  }

  if (error && !analysis) {
    return (
      <section className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-5">
        <h3 className="font-semibold">
          Multi-Timeframe Analysis Unavailable
        </h3>

        <p className="mt-2 text-sm text-amber-200">
          {error}
        </p>

        <p className="mt-2 text-xs leading-5 text-slate-400">
          The selected-timeframe chart and analysis can still work
          independently.
        </p>
      </section>
    )
  }

  if (!analysis) {
    return null
  }

  return (
    <section className="space-y-5 rounded-xl border border-slate-800 bg-[#0d1320] p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-[0.2em] text-cyan-400">
            Top-Down Analysis
          </p>

          <h3 className="mt-2 text-xl font-bold">
            Multi-Timeframe Market Structure
          </h3>

          <p className="mt-1 text-sm text-slate-400">
            {analysis.symbol} · Daily to 15-minute structure
          </p>
        </div>

        <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs text-emerald-300">
          Four timeframes analysed
        </span>
      </div>

      {error && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-amber-200">
          The latest multi-timeframe refresh reported a warning:
          {' '}
          {error}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <BiasCard
          title="Internal Structure Bias"
          bias={analysis.higher_timeframe_bias}
          alignment={analysis.alignment}
        />

        <BiasCard
          title="Major Structure Bias"
          bias={analysis.major_higher_timeframe_bias}
          alignment={analysis.major_alignment}
        />
      </div>

      <div>
        <h4 className="mb-3 text-sm font-semibold text-slate-200">
          Timeframe Comparison
        </h4>

        <div className="overflow-x-auto rounded-lg border border-slate-800">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="bg-[#090d16] text-xs text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">
                  Timeframe
                </th>

                <th className="px-4 py-3 font-medium">
                  Internal Direction
                </th>

                <th className="px-4 py-3 font-medium">
                  Major Direction
                </th>

                <th className="px-4 py-3 font-medium">
                  Internal / Major
                </th>

                <th className="px-4 py-3 font-medium">
                  Internal Events
                </th>

                <th className="px-4 py-3 font-medium">
                  Major Events
                </th>
              </tr>
            </thead>

            <tbody>
              {TIMEFRAMES.map((timeframe) => {
                const internal =
                  analysis.timeframe_analyses[timeframe]

                const major =
                  analysis.major_timeframe_analyses[timeframe]

                return (
                  <tr
                    key={timeframe}
                    className="border-t border-slate-800/70"
                  >
                    <td className="px-4 py-4 font-semibold text-slate-200">
                      {timeframe}
                    </td>

                    <td className="px-4 py-4">
                      <StatusBadge
                        value={
                          analysis.timeframe_directions[timeframe]
                        }
                      />
                    </td>

                    <td className="px-4 py-4">
                      <StatusBadge
                        value={
                          analysis.major_timeframe_directions[
                            timeframe
                          ]
                        }
                      />
                    </td>

                    <td className="px-4 py-4">
                      <StatusBadge
                        value={
                          analysis.internal_major_alignment[
                            timeframe
                          ]
                        }
                      />
                    </td>

                    <td className="px-4 py-4 text-slate-300">
                      {countItems(internal?.events)}
                    </td>

                    <td className="px-4 py-4 text-slate-300">
                      {countItems(major?.major_events)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-lg border border-slate-800 bg-[#090d16] p-4">
        <h4 className="text-sm font-semibold">Volatility Overview</h4>
        <p className="mt-1 text-xs text-slate-500">
          ATR measures price movement. ATR percentage adjusts for price
          level, while percentile compares volatility with prior observations.
        </p>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[620px] text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Timeframe</th>
                <th className="px-4 py-3">ATR</th>
                <th className="px-4 py-3">ATR %</th>
                <th className="px-4 py-3">Percentile</th>
                <th className="px-4 py-3">Classification</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {TIMEFRAMES.map((timeframe) => {
                const current = analysis.volatility_analyses?.[timeframe]?.current
                return (
                  <tr key={timeframe}>
                    <td className="px-4 py-4 text-slate-200">{timeframe}</td>
                    <td className="px-4 py-4 text-slate-300">{formatMetric(current?.atr, 5)}</td>
                    <td className="px-4 py-4 text-slate-300">
                      {formatMetric(current?.atr_percentage, 2)}
                      {current?.atr_percentage != null ? '%' : ''}
                    </td>
                    <td className="px-4 py-4 text-slate-300">
                      {formatMetric(current?.volatility_percentile, 1)}
                      {current?.volatility_percentile != null ? '%' : ''}
                    </td>
                    <td className="px-4 py-4">
                      <VolatilityBadge value={current?.classification} />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-[#090d16] p-4">
          <h4 className="text-sm font-semibold">
            Internal Structure Data
          </h4>

          <div className="mt-3 space-y-2 text-sm text-slate-400">
            {TIMEFRAMES.map((timeframe) => {
              const item =
                analysis.timeframe_analyses[timeframe]

              return (
                <div
                  key={timeframe}
                  className="flex justify-between gap-3"
                >
                  <span>{timeframe}</span>

                  <span>
                    {label(
                      item?.market_structure_classification,
                    )}
                  </span>
                </div>
              )
            })}
          </div>

          {analysis.insufficient_timeframes.length > 0 && (
            <p className="mt-3 border-t border-slate-800 pt-3 text-xs leading-5 text-amber-300">
              Insufficient internal data:{' '}
              {analysis.insufficient_timeframes.join(', ')}
            </p>
          )}
        </div>

        <div className="rounded-lg border border-slate-800 bg-[#090d16] p-4">
          <h4 className="text-sm font-semibold">
            Major Structure Data
          </h4>

          <div className="mt-3 space-y-2 text-sm text-slate-400">
            {TIMEFRAMES.map((timeframe) => {
              const item =
                analysis.major_timeframe_analyses[timeframe]

              return (
                <div
                  key={timeframe}
                  className="flex justify-between gap-3"
                >
                  <span>{timeframe}</span>

                  <span>
                    {label(
                      item?.major_market_structure_classification,
                    )}
                  </span>
                </div>
              )
            })}
          </div>

          {analysis.major_insufficient_timeframes.length > 0 && (
            <p className="mt-3 border-t border-slate-800 pt-3 text-xs leading-5 text-amber-300">
              Insufficient major data:{' '}
              {analysis.major_insufficient_timeframes.join(', ')}
            </p>
          )}
        </div>
      </div>

      <div className="rounded-lg border border-slate-800 bg-[#090d16] p-4">
        <h4 className="text-sm font-semibold">
          How to interpret this dashboard
        </h4>

        <p className="mt-2 text-xs leading-6 text-slate-400">
          Internal structure tracks shorter-term swing behaviour.
          Major structure uses wider swing confirmation and an ATR-based
          prominence filter. Aligned directions indicate agreement
          between the two analyses; conflicting directions indicate
          disagreement. Undetermined or insufficient results should not
          be treated as bullish or bearish confirmation.
        </p>
      </div>

      <p className="text-xs leading-5 text-slate-500">
        These are algorithmic observations of historical candles.
        They are not proof of institutional activity, validated
        predictions, or trade recommendations.
      </p>
    </section>
  )
}

