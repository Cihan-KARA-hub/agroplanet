import { Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip,
  XAxis, YAxis } from 'recharts'
import type { WaterBalanceDay } from '../../api/types'
import { dayToTime, formatDate, formatNumber, timeToDay } from '../../labels'
import { chartMargin, endLabel, timeAxis, tooltipStyle, useChartColors, valueAxis } from './chartTheme'
import { inSeason, waterLevel } from './logic/water'

interface Props {
  days: WaterBalanceDay[]
  window: { from: string; to: string }
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

/**
 * Soil water store: percentage full (single axis) and the stress limit. When the line goes into the red zone
 * the plant suffers from thirst. Water entering the soil (rain, irrigation) is in a separate strip, on the same time axis.
 */
export function SoilWaterChart({ days, window, selectedDay, onSelectDay }: Props) {
  const c = useChartColors()
  const rows = days.filter(inSeason)
  const data = rows.map((d) => {
    const l = waterLevel(d)
    return { t: dayToTime(d.day), pct: round(l.availablePct), stress: round(l.stressPct) }
  })
  const last = data.length - 1
  const x = timeAxis(dayToTime(window.from), dayToTime(window.to), c)
  const click = (s: unknown) => { const t = Number((s as { activeLabel?: number }).activeLabel); if (Number.isFinite(t)) onSelectDay(timeToDay(t)) }
  return (
    <>
      <ResponsiveContainer width="100%" height={240}>
        <ComposedChart data={data} margin={chartMargin} onClick={click}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis {...x} />
          <YAxis {...valueAxis(c)} domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={(v: number) => `%${v}`} />
          <Tooltip {...tooltipStyle(c)} labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
                   formatter={(v, name) => [`%${formatNumber(Number(v))}`, name]} />
          <Area dataKey="stress" name="Stres sınırı" stroke={c.critical} strokeWidth={1} fill={c.critical} fillOpacity={0.1}
                isAnimationActive={false} label={endLabel('stres sınırı', c.critical, last, c.ink)} />
          <Line dataKey="pct" name="Depo doluluğu" stroke={c.water} strokeWidth={2.5} dot={false}
                isAnimationActive={false} label={endLabel('depo', c.water, last, c.ink)} />
          {selectedDay && <ReferenceLine x={dayToTime(selectedDay)} stroke={c.ink} strokeOpacity={0.6} />}
        </ComposedChart>
      </ResponsiveContainer>
      <WaterInStrip days={rows} window={window} selectedDay={selectedDay} onSelectDay={onSelectDay} />
    </>
  )
}

/** Water entering the soil: rain and irrigation, mm. Right under the store chart, on the same time axis. */
export function WaterInStrip({ days, window, selectedDay, onSelectDay, rainKey = 'pEffMm' }:
  Props & { rainKey?: 'pEffMm' }) {
  const c = useChartColors()
  const data = days.map((d) => ({ t: dayToTime(d.day), rain: d[rainKey] >= 0.5 ? round(d[rainKey]) : null,
                                   irrigation: d.irrigationMm > 0 ? round(d.irrigationMm) : null }))
  const hasIrr = data.some((d) => d.irrigation)
  return (
    <figure className="small-chart">
      <figcaption className="muted small">
        Toprağa giren su (mm): <span className="key" style={{ color: c.ink }}><i style={{ background: c.water }} /> yağış</span>
        {hasIrr && <span className="key" style={{ color: c.ink }}><i style={{ background: c.irrigation }} /> sulama</span>}
      </figcaption>
      <ResponsiveContainer width="100%" height={110}>
        <BarChart data={data} margin={{ ...chartMargin, top: 4 }} barGap={0}
                  onClick={(s) => { const t = Number((s as { activeLabel?: number }).activeLabel); if (Number.isFinite(t)) onSelectDay(timeToDay(t)) }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis {...timeAxis(dayToTime(window.from), dayToTime(window.to), c)} />
          <YAxis {...valueAxis(c)} tickFormatter={(v: number) => `${v}`} />
          <Tooltip {...tooltipStyle(c)} labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
                   formatter={(v, name) => [`${formatNumber(Number(v), 1)} mm`, name]} />
          <Bar dataKey="rain" name="Yağış" fill={c.water} barSize={3} radius={[2, 2, 0, 0]} isAnimationActive={false} />
          {hasIrr && <Bar dataKey="irrigation" name="Sulama" fill={c.irrigation} barSize={4} radius={[2, 2, 0, 0]} isAnimationActive={false} />}
          {selectedDay && <ReferenceLine x={dayToTime(selectedDay)} stroke={c.ink} strokeOpacity={0.6} />}
        </BarChart>
      </ResponsiveContainer>
    </figure>
  )
}

function round(n: number): number {
  return Math.round(n * 10) / 10
}
