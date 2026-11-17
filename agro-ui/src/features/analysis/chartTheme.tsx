// The common language of the charts: colour roles, axes, tooltip, card layout.
//
// The colours passed the dataviz validator (including colour blindness, every pair can be told apart):
// greenness = cyan, chlorophyll = orange, water = blue (those that can appear together in the same chart).
// Cyan is below 3:1 on a light background: so we always label the lines directly.
import { useSyncExternalStore, type ReactNode } from 'react'
import { formatShortDate, timeToDay } from '../../labels'

const LIGHT = {
  green: '#1baf7a',      // greenness / leaf area
  chlorophyll: '#eb6834',
  water: '#2a78d6',      // plant water, soil store, rain
  irrigation: '#eb6834', // irrigation: next to rain (blue); the validator rejected the blue–purple pair
  temp: '#eb6834',
  frost: '#2a78d6',
  good: '#0ca30c',
  warning: '#fab219',
  critical: '#d03b3b',
  ink: '#0b0b0b',
  ink2: '#52514e',
  grid: '#e6e5e0',
  axis: '#c9c8c2',
  surface: '#fcfcfb',
  band: '#1baf7a',
}
const DARK: typeof LIGHT = {
  green: '#199e70',
  chlorophyll: '#d95926',
  water: '#3987e5',
  irrigation: '#d95926',
  temp: '#d95926',
  frost: '#3987e5',
  good: '#0ca30c',
  warning: '#fab219',
  critical: '#d03b3b',
  ink: '#f0efec',
  ink2: '#c3c2b7',
  grid: '#2c2c2a',
  axis: '#45453f',
  surface: '#1a1a19',
  band: '#199e70',
}
export type ChartColors = typeof LIGHT

const query = '(prefers-color-scheme: dark)'
function subscribe(cb: () => void) {
  const m = window.matchMedia?.(query)
  m?.addEventListener('change', cb)
  return () => m?.removeEventListener('change', cb)
}

/** Chart colours by light/dark theme (follows changes in the theme). */
export function useChartColors(): ChartColors {
  const dark = useSyncExternalStore(subscribe, () => !!window.matchMedia?.(query).matches, () => false)
  return dark ? DARK : LIGHT
}

/** All time charts use the same window: the cards can be read aligned one under the other. */
export function timeAxis(from: number, to: number, c: ChartColors) {
  return {
    dataKey: 't',
    type: 'number' as const,
    scale: 'time' as const,
    domain: [from, to] as [number, number],
    allowDataOverflow: true,
    tickFormatter: (t: number) => formatShortDate(timeToDay(t)),
    minTickGap: 40,
    tick: { fill: c.ink2, fontSize: 12 },
    stroke: c.axis,
    tickLine: false,
  }
}

export function valueAxis(c: ChartColors, extra: Record<string, unknown> = {}) {
  return { tick: { fill: c.ink2, fontSize: 12 }, stroke: c.axis, tickLine: false, axisLine: false, width: 44, ...extra }
}

export const chartMargin = { top: 18, right: 64, bottom: 0, left: 0 }

/** Recharts ipucu kutusu: sade, temaya uygun. */
export function tooltipStyle(c: ChartColors) {
  return {
    contentStyle: { background: c.surface, border: `1px solid ${c.axis}`, borderRadius: 8, fontSize: 13, color: c.ink },
    labelStyle: { color: c.ink, fontWeight: 600, marginBottom: 4 },
    itemStyle: { color: c.ink, padding: 0 },
    cursor: { stroke: c.axis, strokeWidth: 1 },
  }
}

/**
 * A label directly at the last point of the line (so that colour alone does not carry meaning).
 * Used with Recharts <Line label={endLabel(...)}>.
 */
export function endLabel(text: string, color: string, lastIndex: number, ink: string) {
  // eslint-disable-next-line react/display-name
  return (props: { x?: number | string; y?: number | string; index?: number }) => {
    if (props.index !== lastIndex || props.x == null || props.y == null) return <g />
    const x = Number(props.x), y = Number(props.y)
    return (
      <g>
        <circle cx={x} cy={y} r={3} fill={color} />
        <text x={x + 8} y={y + 4} fontSize={12} fill={ink}>{text}</text>
      </g>
    )
  }
}

/** An analysis section: a title in the form of a question, a one-sentence result, a "how to read" line. */
export function ChartCard({ title, headline, howto, actions, children }:
  { title: string; headline?: ReactNode; howto?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="acard">
      <header className="acard-head">
        <div>
          <h2>{title}</h2>
          {headline && <p className="headline">{headline}</p>}
        </div>
        {actions && <div className="acard-actions">{actions}</div>}
      </header>
      {children}
      {howto && <p className="howto">{howto}</p>}
    </section>
  )
}

/** A small marker on the chart: a thin vertical line + a short label (ReferenceLine label). */
export function markerLabel(text: string, color: string) {
  return { value: text, position: 'top' as const, fill: color, fontSize: 11 }
}
