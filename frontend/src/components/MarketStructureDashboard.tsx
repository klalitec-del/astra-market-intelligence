type StructureDetails = {
  previous_swing_high: number | null
  latest_swing_high: number | null
  highs_direction: string
  previous_swing_low: number | null
  latest_swing_low: number | null
  lows_direction: string
  explanation: string
}

type MarketStructureDashboardProps = {
  classification: 'bullish' | 'bearish' | 'mixed' | 'insufficient'
  structuralDirection: string
  details: StructureDetails
  candlesAnalyzed: number
  timeframe: string
  marketDataSource: string
  analysisInputSource: string
  analysisStatus: string
}

function formatPrice(price: number | null): string {
  return price === null ? 'N/A' : price.toFixed(5)
}

function directionLabel(direction: string): string {
  switch (direction.toLowerCase()) {
    case 'rising':
      return 'Rising ↑'
    case 'falling':
      return 'Falling ↓'
    default:
      return direction.charAt(0).toUpperCase() + direction.slice(1)
  }
}

function classificationStyles(classification: string): string {
  switch (classification) {
    case 'bullish':
      return 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
    case 'bearish':
      return 'border-rose-500/40 bg-rose-500/10 text-rose-300'
    case 'mixed':
      return 'border-amber-500/40 bg-amber-500/10 text-amber-300'
    default:
      return 'border-slate-600 bg-slate-800/50 text-slate-300'
  }
}

function DirectionCard({
  title,
  direction,
  previous,
  latest,
}: {
  title: string
  direction: string
  previous: number | null
  latest: number | null
}) {
  const isRising = direction.toLowerCase() === 'rising'
  const isFalling = direction.toLowerCase() === 'falling'

  const directionColor = isRising
    ? 'text-emerald-300'
    : isFalling
      ? 'text-rose-300'
      : 'text-slate-300'

  return (
    <div className="rounded-xl border border-slate-800 bg-[#090d16] p-4">
      <p className="text-sm text-slate-400">{title}</p>

      <p className={`mt-2 text-lg font-semibold ${directionColor}`}>
        {directionLabel(direction)}
      </p>

      <div className="mt-4 space-y-2">
        <div className="flex items-center justify-between gap-3">
          <span className="text-xs text-slate-500">Previous</span>
          <span className="font-mono text-sm">
            {formatPrice(previous)}
          </span>
        </div>

        <div className="flex items-center justify-between gap-3">
          <span className="text-xs text-slate-500">Latest</span>
          <span className="font-mono text-sm">
            {formatPrice(latest)}
          </span>
        </div>
      </div>
    </div>
  )
}

export default function MarketStructureDashboard({
  classification,
  structuralDirection,
  details,
  candlesAnalyzed,
  timeframe,
  marketDataSource,
  analysisInputSource,
  analysisStatus,
}: MarketStructureDashboardProps) {
  const isSimulated =
    marketDataSource.toLowerCase().includes('simulated') ||
    marketDataSource.toLowerCase().includes('demo')

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-[#0d1320] p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-cyan-400">
            Market Structure
          </p>

          <h3 className="mt-1 text-xl font-bold">
            Structural Overview
          </h3>

          <p className="mt-1 text-sm text-slate-400">
            {timeframe} · {candlesAnalyzed} candles analysed
          </p>
        </div>

        <span
          className={`rounded-full border px-3 py-1 text-xs font-semibold ${classificationStyles(classification)}`}
        >
          {classification.toUpperCase()}
        </span>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-slate-800 p-4">
          <p className="text-sm text-slate-400">
            Structural Direction
          </p>

          <p className="mt-2 text-lg font-semibold">
            {structuralDirection.replaceAll('_', ' ').toUpperCase()}
          </p>

          <p className="mt-1 text-xs leading-5 text-slate-500">
            Based on the backend's structural-break analysis.
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 p-4">
          <p className="text-sm text-slate-400">
            Analysis Status
          </p>

          <p className="mt-2 text-lg font-semibold">
            {analysisStatus.replaceAll('_', ' ')}
          </p>

          <p className="mt-1 text-xs leading-5 text-slate-500">
            Status reported by the analysis engine.
          </p>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <DirectionCard
          title="Swing Highs"
          direction={details.highs_direction}
          previous={details.previous_swing_high}
          latest={details.latest_swing_high}
        />

        <DirectionCard
          title="Swing Lows"
          direction={details.lows_direction}
          previous={details.previous_swing_low}
          latest={details.latest_swing_low}
        />
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#090d16] p-4">
        <p className="text-sm font-semibold">Structure Explanation</p>

        <p className="mt-2 text-sm leading-6 text-slate-300">
          {details.explanation}
        </p>
      </div>

      {/* Data source and verification information */}
      <div className="space-y-3 border-t border-slate-800 pt-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-slate-400">
            Market data provider
          </span>

          <span className="text-xs font-semibold text-cyan-300">
            {marketDataSource || 'Unknown'}
          </span>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-slate-400">
            Analysis input
          </span>

          <span className="text-xs font-semibold text-slate-300">
            {analysisInputSource || 'Unknown'}
          </span>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-slate-400">
            Data verification
          </span>

          <span
            className={`rounded-full px-3 py-1 text-xs ${
              isSimulated
                ? 'bg-amber-500/10 text-amber-300'
                : 'bg-slate-800 text-slate-300'
            }`}
          >
            {isSimulated
              ? 'Simulated data'
              : 'Provider identified · Independent verification not performed'}
          </span>
        </div>
      </div>

      <p className="text-xs leading-5 text-slate-500">
        Structural classifications describe detected historical price
        patterns. They are not validated predictions or trading
        recommendations.
      </p>
    </section>
  )
}