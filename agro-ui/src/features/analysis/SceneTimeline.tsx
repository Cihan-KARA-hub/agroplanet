import { dayToTime, formatShortDate } from '../../labels'
import type { Pass } from './logic/scenes'
import { ndviColor } from './logic/scenes'

interface Props {
  passes: Pass[]
  window: { from: string; to: string }
  selected: string | null
  compare: string | null
  onSelect: (day: string) => void
}

const MONTHS = new Intl.DateTimeFormat('tr-TR', { month: 'short' })

/**
 * The season's timeline: each satellite pass is a dot. Coloured dots are clear days (the colour is that day's
 * mean greenness), small grey dots are cloudy or hazy passes (no map).
 */
export function SceneTimeline({ passes, window, selected, compare, onSelect }: Props) {
  const from = dayToTime(window.from)
  const span = Math.max(1, dayToTime(window.to) - from)
  const x = (day: string) => `${((dayToTime(day) - from) / span) * 100}%`
  const months = monthStarts(window.from, window.to)

  return (
    <div className="timeline" role="group" aria-label="Uydu geçişleri">
      <div className="timeline-track">
        {months.map((m) => (
          <span key={m} className="timeline-month" style={{ left: x(m) }}>
            {MONTHS.format(new Date(m))}
          </span>
        ))}
        {passes.map((p) => p.clear ? (
          <button
            key={p.day}
            type="button"
            className={`timeline-dot${p.day === selected ? ' is-a' : ''}${p.day === compare ? ' is-b' : ''}`}
            style={{ left: x(p.day), background: ndviColor(p.point.ndvi) }}
            title={`${formatShortDate(p.day)} · yeşillik ${p.point.ndvi?.toFixed(2)}`}
            aria-label={formatShortDate(p.day)}
            onClick={() => onSelect(p.day)}
          >
            {p.day === selected && <span className="timeline-tag">{compare ? 'A' : formatShortDate(p.day)}</span>}
            {p.day === compare && <span className="timeline-tag tag-b">B</span>}
          </button>
        ) : (
          <span key={p.day} className="timeline-cloud" style={{ left: x(p.day) }}
                title={`${formatShortDate(p.day)} · ${p.point.hazy ? 'puslu' : 'bulutlu'}`} />
        ))}
      </div>
    </div>
  )
}

function monthStarts(from: string, to: string): string[] {
  const out: string[] = []
  const d = new Date(from.slice(0, 7) + '-01')
  d.setMonth(d.getMonth() + 1)
  while (d.toISOString().slice(0, 10) <= to) {
    out.push(d.toISOString().slice(0, 10))
    d.setMonth(d.getMonth() + 1)
  }
  return out
}
