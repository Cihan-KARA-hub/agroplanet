import type { Detection, FieldEvent, SeasonAnalysis } from '../../api/types'
import { DETECTION_LABELS, EVENT_LABELS, dayToTime } from '../../labels'
import { dayMonth, phases } from './logic/stories'

interface Props {
  a: SeasonAnalysis
  events: FieldEvent[]
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

const PIN_DETECTIONS = new Set(['ani', 'olgunlasma_hizlanan', 'hasat'])

/**
 * Season strip: the stages from sowing to harvest and important days. All the charts below use the same time
 * window; this strip is the common "calendar" of all of them.
 */
export function SeasonStrip({ a, events, selectedDay, onSelectDay }: Props) {
  const from = dayToTime(a.window.from)
  const span = Math.max(1, dayToTime(a.window.to) - from)
  const pos = (d: string) => Math.min(100, Math.max(0, ((dayToTime(d) - from) / span) * 100))
  const ph = phases(a)
  const pins: { day: string; text: string; kind: 'sen' | 'model' }[] = [
    ...events.map((e) => ({ day: e.day, text: EVENT_LABELS[e.kind], kind: 'sen' as const })),
    ...a.detections.filter((d: Detection) => d.kind === 'ndvi_drop' && PIN_DETECTIONS.has(d.subtype))
      .map((d) => ({ day: d.dayTo, text: shortDetection(d.subtype), kind: 'model' as const })),
  ]
  const s = a.season
  const keyDays = [
    { day: s.plantingDate, text: 'ekim' },
    a.summary?.peak && { day: a.summary.peak, text: 'zirve' },
    s.harvestDate && { day: s.harvestDate, text: 'hasat' },
  ].filter(Boolean) as { day: string; text: string }[]

  return (
    <div className="strip-season" role="img" aria-label={ph.map((p) => `${p.label}: ${dayMonth(p.from)} – ${dayMonth(p.to)}`).join('; ')}>
      <div className="strip-track">
        {ph.map((p) => (
          <button key={p.key} type="button" className={`strip-phase phase-${p.key}`}
                  style={{ left: `${pos(p.from)}%`, width: `${pos(p.to) - pos(p.from)}%` }}
                  title={`${p.label}: ${dayMonth(p.from)} – ${dayMonth(p.to)} (${p.hint})`}
                  onClick={() => onSelectDay(p.from)}>
            <span>{pos(p.to) - pos(p.from) >= 9 ? p.label : ''}</span>
          </button>
        ))}
        {selectedDay && <span className="strip-now" style={{ left: `${pos(selectedDay)}%` }} aria-hidden />}
      </div>
      <div className="strip-days">
        {keyDays.map((k) => (
          <span key={k.text} style={{ left: `${pos(k.day)}%` }}><b>{k.text}</b> {dayMonth(k.day)}</span>
        ))}
      </div>
      {pins.length > 0 && (
        <div className="strip-pins">
          {pins.map((p, i) => (
            <button key={i} type="button" className={`pin pin-${p.kind}`} style={{ left: `${pos(p.day)}%` }}
                    onClick={() => onSelectDay(p.day)} title={`${dayMonth(p.day)}: ${p.text}`}>
              {p.kind === 'sen' ? '● ' : '▲ '}{p.text}
            </button>
          ))}
        </div>
      )}
      <p className="strip-legend">
        <span className="pin-sen">● senin kaydın</span>
        <span className="pin-model">▲ uydunun bulduğu olay</span>
      </p>
    </div>
  )
}

function shortDetection(subtype: string): string {
  return subtype === 'ani' ? 'ani düşüş' : subtype === 'hasat' ? 'hasat/sürüm' : subtype === 'olgunlasma_hizlanan' ? 'hızlanan kuruma' : (DETECTION_LABELS[subtype] ?? subtype)
}
