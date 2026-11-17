import { CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis }
  from 'recharts'
import type { Detection, SeasonAnalysis } from '../../api/types'
import { dayToTime, formatDate, formatNumber, timeToDay } from '../../labels'
import { chartMargin, markerLabel, timeAxis, tooltipStyle, useChartColors, valueAxis } from './chartTheme'

const WET_LABEL: Record<string, string> = { yagmur: 'yağmur', sulama: 'sulama', sulama_adayi: 'sulama?', islanma: 'ıslanma' }

/**
 * Radar: how wet the soil surface is relative to its normal for that season (dB). The satellite's
 * different passes (orbits) are computed against their own normals and combined into a single line.
 */
export function RadarChart({ radar, detections, window }:
  { radar: SeasonAnalysis['radar']; detections: Detection[]; window: { from: string; to: string } }) {
  const c = useChartColors()
  const byDay = new Map<number, number[]>()
  for (const r of radar) {
    if (r.vvAnomalyDb == null) continue
    const t = dayToTime(r.day)
    byDay.set(t, [...(byDay.get(t) ?? []), r.vvAnomalyDb])
  }
  const data = [...byDay.entries()].sort((a, b) => a[0] - b[0])
    .map(([t, v]) => ({ t, wet: Math.round((v.reduce((s, x) => s + x, 0) / v.length) * 10) / 10 }))
  const wet = detections.filter((d) => d.kind === 'wet')
  return (
    <ResponsiveContainer width="100%" height={220}>
      <ComposedChart data={data} margin={chartMargin}>
        <CartesianGrid stroke={c.grid} vertical={false} />
        <XAxis {...timeAxis(dayToTime(window.from), dayToTime(window.to), c)} />
        <YAxis {...valueAxis(c)} tickFormatter={(v: number) => `${v > 0 ? '+' : ''}${v}`} />
        <Tooltip {...tooltipStyle(c)} labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
                 formatter={(v) => [`${Number(v) > 0 ? '+' : ''}${formatNumber(Number(v), 1)} dB`, 'Normale göre ıslaklık']} />
        <ReferenceLine y={0} stroke={c.axis} label={{ ...markerLabel('normal', c.ink2), position: 'insideLeft' }} />
        {wet.map((w) => (
          <ReferenceLine key={w.dayTo} x={dayToTime(w.dayTo)} ifOverflow="hidden"
                         stroke={w.subtype === 'yagmur' ? c.water : c.irrigation}
                         label={markerLabel(WET_LABEL[w.subtype] ?? w.subtype, w.subtype === 'yagmur' ? c.water : c.irrigation)} />
        ))}
        <Line dataKey="wet" name="Normale göre ıslaklık" stroke={c.water} strokeWidth={2} dot={{ r: 2.5, fill: c.water, stroke: c.water }}
              isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}
