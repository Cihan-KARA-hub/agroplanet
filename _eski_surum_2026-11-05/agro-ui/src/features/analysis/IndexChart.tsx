import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceArea, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis } from 'recharts'
import type { Detection, FieldEvent, OpticalPoint } from '../../api/types'
import { DETECTION_LABELS, EVENT_LABELS, dayToTime, formatDate, timeToDay } from '../../labels'
import { COLORS, timeAxis } from './chartTheme'

interface Props {
  optical: OpticalPoint[]
  detections: Detection[]
  events: FieldEvent[]
  window: { from: string; to: string }
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

/**
 * Uydu indeksleri: NDVI (yeşillik) ve tarla içi %10–%90 bandı, NDRE (klorofil), NDMI (su).
 * Turuncu alanlar modelin bulduğu NDVI düşüşleri, kırmızı çizgiler senin girdiğin saha olayları.
 * Bir noktaya tıklayınca o günün uydu haritası açılır.
 */
export function IndexChart({ optical, detections, events, window, selectedDay, onSelectDay }: Props) {
  const data = optical
    .filter((o) => o.ndvi != null)
    .map((o) => ({
      t: dayToTime(o.day),
      ndvi: o.ndvi,
      ndre: o.ndre,
      ndmi: o.ndmi,
      band: o.ndviP10 != null && o.ndviP90 != null ? [o.ndviP10, o.ndviP90] : null,
    }))
  const hazy = optical.filter((o) => o.hazy)
  const drops = detections.filter((d) => d.kind === 'ndvi_drop')
  const from = dayToTime(window.from)
  const to = dayToTime(window.to)

  return (
    <ResponsiveContainer width="100%" height={320}>
      <ComposedChart
        data={data}
        margin={{ top: 10, right: 16, bottom: 0, left: -10 }}
        onClick={(state) => {
          const t = Number((state as { activeLabel?: number }).activeLabel)
          if (Number.isFinite(t)) onSelectDay(timeToDay(t))
        }}
      >
        <CartesianGrid stroke={COLORS.grid} vertical={false} />
        <XAxis {...timeAxis} domain={[from, to]} allowDataOverflow />
        <YAxis domain={[-0.2, 1]} ticks={[0, 0.2, 0.4, 0.6, 0.8, 1]} />
        <Tooltip
          labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
          formatter={(v, name) => [Array.isArray(v) ? v.map((x) => Number(x).toFixed(2)).join(' – ')
            : Number(v).toFixed(2), name]}
        />
        <Legend />
        {drops.map((d) => (
          <ReferenceArea key={`d-${d.dayFrom}`} x1={dayToTime(d.dayFrom)} x2={dayToTime(d.dayTo)}
                         fill={COLORS.detection} fillOpacity={0.15} ifOverflow="hidden"
                         label={{ value: '▼', position: 'insideTop', fill: COLORS.detection }}>
            <title>{DETECTION_LABELS[d.subtype] ?? d.subtype}</title>
          </ReferenceArea>
        ))}
        {events.map((e) => (
          <ReferenceLine key={`e-${e.id}`} x={dayToTime(e.day)} stroke={COLORS.event} strokeDasharray="4 3"
                         ifOverflow="hidden"
                         label={{ value: EVENT_LABELS[e.kind], position: 'insideTopRight', fill: COLORS.event, fontSize: 11 }} />
        ))}
        {hazy.map((h) => (
          <ReferenceLine key={`h-${h.day}`} x={dayToTime(h.day)} stroke={COLORS.raw} strokeOpacity={0.4}
                         ifOverflow="hidden" />
        ))}
        {selectedDay && <ReferenceLine x={dayToTime(selectedDay)} stroke="#000" strokeOpacity={0.5} ifOverflow="hidden" />}
        <Area dataKey="band" name="NDVI %10–%90" stroke="none" fill={COLORS.band} fillOpacity={0.15}
              isAnimationActive={false} />
        <Line dataKey="ndvi" name="NDVI (yeşillik)" stroke={COLORS.ndvi} strokeWidth={2} dot={{ r: 2 }}
              isAnimationActive={false} />
        <Line dataKey="ndre" name="NDRE (klorofil)" stroke={COLORS.ndre} strokeWidth={1.5} dot={false}
              isAnimationActive={false} />
        <Line dataKey="ndmi" name="NDMI (su)" stroke={COLORS.ndmi} strokeWidth={1.5} dot={false}
              isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}
