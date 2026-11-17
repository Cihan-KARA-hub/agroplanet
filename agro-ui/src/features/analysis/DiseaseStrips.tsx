import type { SeasonAnalysis } from '../../api/types'
import { DISEASE_LABELS, dayToTime, formatShortDate } from '../../labels'

const DAY = 86_400_000

/** Disease risk strips: orange = medium, red = high risk (number of suitable days in the last 14 days). */
export function DiseaseStrips({ disease, window }: Pick<SeasonAnalysis, 'disease' | 'window'>) {
  const from = dayToTime(window.from)
  const span = dayToTime(window.to) - from + DAY
  const pos = (day: string) => `${((dayToTime(day) - from) / span) * 100}%`
  return (
    <div className="strips">
      {disease.map((d) => (
        <div key={d.disease} className="strip-row">
          <div className="strip-label">{DISEASE_LABELS[d.disease] ?? d.disease}</div>
          <div className="strip">
            {d.days.map((r) => (
              <span key={r.day} className={`strip-day strip-${r.level}`}
                    style={{ left: pos(r.day), width: `${(DAY / span) * 100}%` }}
                    title={`${formatShortDate(r.day)}: ${r.level === 'yuksek' ? 'yüksek' : 'orta'} risk`} />
            ))}
            {d.days.length === 0 && <span className="strip-none">risk yok</span>}
          </div>
        </div>
      ))}
      <div className="strip-row">
        <div />
        <div className="strip-axis">
          <span>{formatShortDate(window.from)}</span>
          <span>{formatShortDate(window.to)}</span>
        </div>
      </div>
    </div>
  )
}
