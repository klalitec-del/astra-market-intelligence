import { useEffect, useRef } from 'react'
import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  type Time,
} from 'lightweight-charts'

type Candle = {
  timestamp: string
  open: number
  high: number
  low: number
  close: number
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

type Swing = {
  type: string
  timestamp: string
  price: number
}

type MarketChartProps = {
  candles: Candle[]
  events: StructureEvent[]
  swings: Swing[]
  selectedEvent: StructureEvent | null
}

function toChartTime(timestamp: string): Time {
  return Math.floor(
    new Date(timestamp).getTime() / 1000,
  ) as Time
}

export default function MarketChart({
  candles,
  events,
  swings,
  selectedEvent,
}: MarketChartProps) {
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const container = containerRef.current

    if (!container || candles.length === 0) return

    const chart = createChart(container, {
      width: container.clientWidth,
      height: 420,
      layout: {
        background: {
          type: ColorType.Solid,
          color: '#0d1320',
        },
        textColor: '#94a3b8',
      },
      grid: {
        vertLines: { color: '#172033' },
        horzLines: { color: '#172033' },
      },
      rightPriceScale: {
        borderColor: '#263247',
      },
      timeScale: {
        borderColor: '#263247',
        timeVisible: true,
        secondsVisible: false,
      },
      crosshair: {
        vertLine: { color: '#64748b' },
        horzLine: { color: '#64748b' },
      },
    })

    const series = chart.addSeries(CandlestickSeries, {
      upColor: '#10b981',
      downColor: '#f43f5e',
      borderUpColor: '#10b981',
      borderDownColor: '#f43f5e',
      wickUpColor: '#10b981',
      wickDownColor: '#f43f5e',
    })

    // Render the candlestick data.
    series.setData(
      candles.map((candle) => ({
        time: toChartTime(candle.timestamp),
        open: candle.open,
        high: candle.high,
        low: candle.low,
        close: candle.close,
      })),
    )

    // Draw the selected event's reference price level.
    if (selectedEvent) {
      const lineColor =
        selectedEvent.type === 'BOS'
          ? '#10b981'
          : selectedEvent.type === 'CHOCH'
            ? '#a78bfa'
            : '#f59e0b'

      series.createPriceLine({
        price: selectedEvent.level,
        color: lineColor,
        lineWidth: 2,
        lineStyle: 2,
        axisLabelVisible: true,
        title:
          selectedEvent.type === 'liquidity_sweep'
            ? 'Swept level'
            : `${selectedEvent.type} level`,
      })
    }

    // Highlight the original swing associated with the selected event.
    const swingMarkers = swings.map((swing) => {
      const isReferenceSwing =
        selectedEvent !== null &&
        selectedEvent.level_timestamp !== undefined &&
        toChartTime(swing.timestamp) ===
          toChartTime(selectedEvent.level_timestamp) &&
        swing.price === selectedEvent.level

      const isSwingHigh = swing.type === 'swing_high'

      return {
        time: toChartTime(swing.timestamp),
        position: isSwingHigh
          ? 'aboveBar' as const
          : 'belowBar' as const,
        color: isReferenceSwing
          ? '#ffffff'
          : isSwingHigh
            ? '#f59e0b'
            : '#38bdf8',
        shape: isReferenceSwing
          ? 'square' as const
          : isSwingHigh
            ? 'arrowDown' as const
            : 'arrowUp' as const,
        text: isReferenceSwing
          ? `▶ ${isSwingHigh ? 'SH' : 'SL'}`
          : isSwingHigh
            ? 'SH'
            : 'SL',
      }
    })

    // Mark BOS, CHOCH, and liquidity-sweep events.
    const eventMarkers = events.map((event) => {
      const isSelected =
        selectedEvent !== null &&
        selectedEvent.timestamp === event.timestamp &&
        selectedEvent.type === event.type &&
        selectedEvent.level === event.level

      let position: 'aboveBar' | 'belowBar' = 'aboveBar'
      let color = '#f59e0b'

      if (event.type === 'liquidity_sweep') {
        position =
          event.direction === 'below_low'
            ? 'belowBar'
            : 'aboveBar'
      } else {
        position =
          event.direction === 'bullish'
            ? 'belowBar'
            : 'aboveBar'

        color =
          event.type === 'BOS'
            ? '#10b981'
            : event.type === 'CHOCH'
              ? '#a78bfa'
              : '#f59e0b'
      }

      return {
        time: toChartTime(event.timestamp),
        position,
        color: isSelected ? '#ffffff' : color,
        shape: isSelected
          ? 'square' as const
          : 'circle' as const,
        text: isSelected
          ? `▶ ${event.type}`
          : event.type === 'liquidity_sweep'
            ? 'SWEEP'
            : event.type,
      }
    })

    // Sort markers chronologically before adding them to the chart.
    const markers = [...swingMarkers, ...eventMarkers].sort(
      (a, b) => Number(a.time) - Number(b.time),
    )

    createSeriesMarkers(series, markers)

    // Show the full chart initially.
    chart.timeScale().fitContent()

    // Focus the chart around the selected event.
    if (selectedEvent) {
      const selectedIndex = candles.findIndex(
        (candle) =>
          toChartTime(candle.timestamp) ===
          toChartTime(selectedEvent.timestamp),
      )

      if (selectedIndex !== -1) {
        const from = Math.max(0, selectedIndex - 15)
        const to = Math.min(
          candles.length - 1,
          selectedIndex + 15,
        )

        chart.timeScale().setVisibleLogicalRange({
          from,
          to,
        })
      }
    }

    // Keep the chart responsive when its container resizes.
    const observer = new ResizeObserver(() => {
      chart.applyOptions({
        width: container.clientWidth,
      })
    })

    observer.observe(container)

    return () => {
      observer.disconnect()
      chart.remove()
    }
  }, [candles, events, swings, selectedEvent])

  return (
    <div className="w-full overflow-hidden rounded-lg">
      <div
        ref={containerRef}
        className="w-full"
      />

      {selectedEvent && (
        <div className="mt-3 rounded-lg border border-sky-800 bg-sky-950/30 p-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-sky-400">
            Selected chart event
          </p>

          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-semibold text-slate-100">
              {selectedEvent.type.replaceAll('_', ' ')}
            </span>

            <span className="font-mono text-sm text-sky-300">
              {selectedEvent.price.toFixed(5)}
            </span>
          </div>

          <p className="mt-1 text-xs text-slate-400">
            {new Date(selectedEvent.timestamp).toLocaleString()}
          </p>

          <p className="mt-2 text-sm text-slate-300">
            <span className="text-slate-400">
              Reference level:{' '}
            </span>

            <span className="font-mono">
              {selectedEvent.level.toFixed(5)}
            </span>
          </p>

          <p className="mt-2 text-sm leading-6 text-slate-300">
            {selectedEvent.explanation}
          </p>

          {selectedEvent.confirmation && (
            <p className="mt-2 text-xs text-slate-400">
              Confirmation:{' '}
              {selectedEvent.confirmation.replaceAll('_', ' ')}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
