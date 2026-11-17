import { useEffect, useMemo, useState, type KeyboardEvent } from 'react'
import type { AnalysisImage, Assessment, Field, OpticalPoint, WaterBalanceDay, WeatherDay } from '../../api/types'
import { formatDate } from '../../labels'
import { DayFacts } from './DayFacts'
import { IndexMap } from './IndexMap'
import { LAYERS, PHENOLOGY_LEGEND } from './layers'
import { Legend } from './Legend'
import { SceneTimeline } from './SceneTimeline'
import { type MapLayer, clearDays, defaultCompareDay, nearestDay, passes, stepDay } from './logic/scenes'
import { waterDayOn } from './logic/water'

interface Props {
  field: Pick<Field, 'id' | 'name' | 'geometry'>
  images: AnalysisImage[]
  optical: OpticalPoint[]
  weather: WeatherDay[]
  waterBalance: WaterBalanceDay[]
  assessments: Assessment[]
  window: { from: string; to: string }
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

type View = MapLayer | 'phenology_map'
const PLAY_MS = 900

/**
 * Browsing the field day by day: pick a day from the timeline, move with ‹ › or the keyboard arrows,
 * play the season with ▶; put two days side by side with "Karşılaştır" (Compare).
 */
export function DayExplorer({ field, images, optical, weather, waterBalance, assessments, window, selectedDay, onSelectDay }: Props) {
  const [view, setView] = useState<View>('ndvi_map')
  const [compare, setCompare] = useState(false)
  const [target, setTarget] = useState<'A' | 'B'>('A')
  const [dayB, setDayB] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)

  const layer: MapLayer = view === 'phenology_map' ? 'ndvi_map' : view
  const ps = useMemo(() => passes(optical, images, layer), [optical, images, layer])
  const days = useMemo(() => clearDays(ps), [ps])
  const dayA = nearestDay(days, selectedDay)
  const b = compare ? (dayB && days.includes(dayB) ? dayB : defaultCompareDay(days, dayA)) : null
  const phenology = images.find((i) => i.kind === 'phenology_map') ?? null

  useEffect(() => {
    if (!playing) return
    const id = setInterval(() => {
      const next = stepDay(days, dayA, 1)
      if (!next || next === dayA) setPlaying(false)
      else onSelectDay(next)
    }, PLAY_MS)
    return () => clearInterval(id)
  }, [playing, days, dayA, onSelectDay])

  const select = (day: string) => {
    if (compare && target === 'B') setDayB(day)
    else onSelectDay(day)
  }
  const step = (dir: -1 | 1) => {
    if (compare && target === 'B') setDayB(stepDay(days, b, dir))
    else { const d = stepDay(days, dayA, dir); if (d) onSelectDay(d) }
  }
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); step(-1) }
    if (e.key === 'ArrowRight') { e.preventDefault(); step(1) }
  }

  if (days.length === 0 && !phenology) return <p className="muted">Bu sezon için uydu haritası yok.</p>
  const imageFor = (day: string | null) => images.find((i) => i.kind === layer && i.day === day) ?? null
  const pointFor = (day: string | null) => optical.find((o) => o.day === day) ?? null
  const legend = view === 'phenology_map' ? PHENOLOGY_LEGEND : LAYERS[layer]

  return (
    <div className="explorer" tabIndex={0} onKeyDown={onKey}>
      <div className="explorer-bar">
        <div className="segmented">
          {(Object.keys(LAYERS) as MapLayer[]).filter((k) => images.some((i) => i.kind === k)).map((k) => (
            <button key={k} className={view === k ? '' : 'secondary'} title={LAYERS[k].hint} onClick={() => setView(k)}>
              {LAYERS[k].label}
            </button>
          ))}
          {phenology && (
            <button className={view === 'phenology_map' ? '' : 'secondary'} onClick={() => { setView('phenology_map'); setPlaying(false) }}
                    title="Tarlanın hangi kısmı erken, hangisi geç sarardı">
              Sararma haritası
            </button>
          )}
        </div>
        {view !== 'phenology_map' && (
          <label className="inline small">
            <input type="checkbox" checked={compare} onChange={(e) => { setCompare(e.target.checked); setTarget('A'); setPlaying(false) }} />
            İki günü karşılaştır
          </label>
        )}
      </div>

      {view === 'phenology_map' ? (
        <>
          <p className="muted small">
            Her nokta o kısmın tarlanın geneline göre kaç gün erken (kırmızı) ya da geç (mavi) sarardığını
            gösterir. Erken sararan yerler çoğunlukla susuz, zayıf ya da hastalıklı kısımlardır.
          </p>
          <IndexMap field={field} image={phenology} height={420} />
        </>
      ) : (
        <>
          <div className="explorer-nav">
            <button className="secondary" onClick={() => step(-1)} aria-label="Önceki net gün">‹</button>
            <button className="secondary" onClick={() => setPlaying(!playing)} disabled={compare}
                    aria-label={playing ? 'Durdur' : 'Sezonu oynat'}>{playing ? '❚❚' : '▶'}</button>
            <button className="secondary" onClick={() => step(1)} aria-label="Sonraki net gün">›</button>
            {compare && (
              <div className="segmented">
                <button className={target === 'A' ? '' : 'secondary'} onClick={() => setTarget('A')}>A gününü seç</button>
                <button className={target === 'B' ? '' : 'secondary'} onClick={() => setTarget('B')}>B gününü seç</button>
              </div>
            )}
            <span className="muted small">
              {days.length} net gün · gri noktalar bulutlu geçişler · ← → tuşlarıyla da gezebilirsin
            </span>
          </div>
          <SceneTimeline passes={ps} window={window} selected={dayA} compare={b} onSelect={select} />

          <div className={compare ? 'compare' : ''}>
            {(compare ? [['A', dayA], ['B', b]] as const : [['', dayA]] as const).map(([tag, day]) => (
              <div key={tag || 'single'} className="compare-pane">
                <div className="compare-head">
                  {tag && <span className={`tag tag-${tag.toLowerCase()}`}>{tag}</span>}
                  <strong>{formatDate(day)}</strong>
                  {compare && b && dayA && tag === 'B' && (
                    <span className="muted small"> · A'dan {Math.round(Math.abs(Date.parse(dayA) - Date.parse(b)) / 86_400_000)} gün {b < dayA ? 'önce' : 'sonra'}</span>
                  )}
                </div>
                <IndexMap field={field} image={imageFor(day)} height={compare ? 300 : 400} />
                {day && (
                  <DayFacts day={day} point={pointFor(day)} season={optical} weather={weather}
                            assessment={assessments.find((a) => a.day === day) ?? null}
                            water={waterDayOn(waterBalance, day)}
                            versus={laterOfPair(compare, day, dayA, b) ? pointFor(day === dayA ? b : dayA) : undefined} />
                )}
              </div>
            ))}
          </div>
        </>
      )}
      <Legend {...legend} />
    </div>
  )
}

/** Change arrows are shown only on the later day, relative to the earlier day ("what changed since that day"). */
function laterOfPair(compare: boolean, day: string | null, a: string | null, b: string | null): boolean {
  if (!compare || !day || !a || !b || a === b) return false
  return day === (a > b ? a : b)
}
