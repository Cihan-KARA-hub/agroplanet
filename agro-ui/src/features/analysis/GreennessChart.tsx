import { useState } from 'react'
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis,
  YAxis } from 'recharts'
import type { FieldEvent, OpticalPoint } from '../../api/types'
import { EVENT_LABELS, dayToTime, formatDate, formatNumber, timeToDay } from '../../labels'
import { chartMargin, endLabel, markerLabel, timeAxis, tooltipStyle, useChartColors, valueAxis } from './chartTheme'

interface Props {
  optical: OpticalPoint[]
  events: FieldEvent[]
  window: { from: string; to: string }
  peak: string | null
  senescence: string | null
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

type Extra = 'ndre' | 'ndmi'
const EXTRA: Record<Extra, { label: string; hint: string }> = {
  ndre: { label: 'Klorofil (NDRE)', hint: 'en gür dönemde bile tarlalar arası farkı gösterir' },
  ndmi: { label: 'Bitkideki su (NDMI)', hint: 'yaprak ve gövdedeki su; toprak çıplakken eksiye iner' },
}

/**
 * Greenness (NDVI) curve: a single measure, a single axis (0–1). The shading is the spread within the field (80% of
 * the pixels fall in this range). Chlorophyll and plant water are on the same scale, so they can be added if wanted.
 */
export function GreennessChart({ optical, events, window, peak, senescence, selectedDay, onSelectDay }: Props) {
  const c = useChartColors()
  const [extra, setExtra] = useState<Extra[]>([])
  const data = optical.filter((o) => o.ndvi != null).map((o) => ({
    t: dayToTime(o.day), ndvi: o.ndvi, ndre: o.ndre, ndmi: o.ndmi,
    band: o.ndviP10 != null && o.ndviP90 != null ? [o.ndviP10, o.ndviP90] : null,
  }))
  const last = data.length - 1
  const toggle = (k: Extra) => setExtra((x) => (x.includes(k) ? x.filter((y) => y !== k) : [...x, k]))
  const color = { ndre: c.chlorophyll, ndmi: c.water }

  return (
    <>
      <div className="chips" role="group" aria-label="Grafiğe ekle">
        <span className="chip chip-fixed"><i style={{ background: c.green }} /> Yeşillik (NDVI)</span>
        {(Object.keys(EXTRA) as Extra[]).map((k) => (
          <button key={k} type="button" className={`chip${extra.includes(k) ? ' on' : ''}`}
                  aria-pressed={extra.includes(k)} title={EXTRA[k].hint} onClick={() => toggle(k)}>
            <i style={{ background: color[k] }} /> {extra.includes(k) ? '' : '+ '}{EXTRA[k].label}
          </button>
        ))}
      </div>
      <ResponsiveContainer width="100%" height={300}>
        <ComposedChart data={data} margin={chartMargin}
                       onClick={(s) => { const t = Number((s as { activeLabel?: number }).activeLabel); if (Number.isFinite(t)) onSelectDay(timeToDay(t)) }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis {...timeAxis(dayToTime(window.from), dayToTime(window.to), c)} />
          <YAxis {...valueAxis(c)} domain={[extra.includes('ndmi') ? -0.2 : 0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]}
                 tickFormatter={(v: number) => formatNumber(v, 2)} />
          <Tooltip {...tooltipStyle(c)} labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
                   formatter={(v, name) => [Array.isArray(v)
                     ? `${formatNumber(Number(v[0]), 2)} – ${formatNumber(Number(v[1]), 2)}`
                     : formatNumber(Number(v), 2), name]} />
          {peak && <ReferenceLine x={dayToTime(peak)} stroke={c.axis} label={markerLabel('zirve', c.ink2)} />}
          {senescence && <ReferenceLine x={dayToTime(senescence)} stroke={c.axis} label={markerLabel('sararma', c.ink2)} />}
          {events.map((e) => (
            <ReferenceLine key={e.id} x={dayToTime(e.day)} stroke={c.critical} ifOverflow="hidden"
                           label={markerLabel(`● ${EVENT_LABELS[e.kind]}`, c.critical)} />
          ))}
          {selectedDay && <ReferenceLine x={dayToTime(selectedDay)} stroke={c.ink} strokeOpacity={0.6} />}
          <Area dataKey="band" name="Tarlanın %80'i bu aralıkta" stroke="none" fill={c.band} fillOpacity={0.16}
                isAnimationActive={false} />
          <Line dataKey="ndvi" name="Yeşillik" stroke={c.green} strokeWidth={2} dot={{ r: 2.5, fill: c.green, stroke: c.green }}
                isAnimationActive={false} label={endLabel('yeşillik', c.green, last, c.ink)} />
          {extra.map((k) => (
            <Line key={k} dataKey={k} name={EXTRA[k].label} stroke={color[k]} strokeWidth={2} dot={false}
                  isAnimationActive={false} label={endLabel(k === 'ndre' ? 'klorofil' : 'su', color[k], last, c.ink)} />
          ))}
        </ComposedChart>
      </ResponsiveContainer>
    </>
  )
}
