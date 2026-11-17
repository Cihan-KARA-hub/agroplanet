import { CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis,
  YAxis } from 'recharts'
import type { Assessment, Crop, OpticalPoint } from '../../api/types'
import { CANOPY_LABELS, CONFIDENCE_LABELS, CROP_LABELS, WATER_ASSESSMENT_LABELS, dayToTime, formatDate,
  formatNumber, timeToDay } from '../../labels'
import { chartMargin, endLabel, markerLabel, timeAxis, tooltipStyle, useChartColors, valueAxis,
  type ChartColors } from './chartTheme'
import { flagRuns, isFlagged, type FlagRun } from './logic/flags'

interface Props {
  crop: Crop
  window: { from: string; to: string }
  optical: OpticalPoint[]
  assessments: Assessment[]
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

const LEAF_ANGLE: Record<Crop, string> = {
  bugday: 'dik', arpa: 'dik', sogan: 'dik', misir: 'orta', aycicegi: 'yatay', kanola: 'yatay',
}

/**
 * Leaves and water: the leaf area and leaf chlorophyll of the ESA biophysical model, the daily
 * assessment (are leaves declining / yellowing; do the satellite and FAO-56 agree on water).
 */
export function PlantStatus({ crop, window, optical, assessments, selectedDay, onSelectDay }: Props) {
  const c = useChartColors()
  const bio = optical.filter((o) => o.lai != null)
  if (bio.length === 0) {
    return (
      <p className="muted">
        Bu sezon için yaprak alanı ve klorofil henüz hesaplanmadı. Ek uydu bantları analiz motorunun bir sonraki
        çalıştırmasında indirilir.
      </p>
    )
  }
  const data = bio.map((o) => ({ t: dayToTime(o.day), lai: o.lai, cab: o.cab }))
  const flagged = assessments.filter(isFlagged)
  const rows = flagRuns(assessments)
  const evaluated = assessments.filter((a) => !a.skipped).length
  const markers = flagRuns(assessments.map((a) => (a.canopy === 'sararma' || a.canopy === 'yaprak_kaybi' ? a : { ...a, water: null })),
    (a) => String(a.canopy)).filter((r) => r.canopy === 'sararma' || r.canopy === 'yaprak_kaybi')
  const common = { c, data, window, markers, selectedDay, onSelectDay }

  return (
    <div>
      <div className="small-multiples">
      <SmallChart {...common} dataKey="lai" color={c.green} title="Yaprak alanı" unit="m²/m²" digits={1}
                  sub="Bitki ne kadar yaprak yaptı: 1 m² toprağın üstündeki yaprak alanı." />
      <SmallChart {...common} dataKey="cab" color={c.chlorophyll} title="Yaprak klorofili" unit="µg/cm²" digits={0}
                  sub="Yaprak ne kadar yeşil. Bitki küçükken (yaprak alanı 1'in altında) hesaplanmaz." />
      </div>

      {flagged.length === 0 ? (
        <p>{evaluated > 0 ? `Değerlendirilen ${evaluated} günün hiçbirinde uyarı yok.` : 'Henüz değerlendirilebilen gün yok.'}</p>
      ) : (
        <table>
          <thead><tr><th>Dönem</th><th>Yapraklar</th><th>Su</th><th>Gerekçe</th></tr></thead>
          <tbody>
            {rows.map((r) => { const a = r.items.at(-1)!; return (
              <tr key={r.from} onClick={() => onSelectDay(r.from)} className="clickable">
                <td>{period(r)}</td>
                <td>{a.canopy ? CANOPY_LABELS[a.canopy] : '—'}</td>
                <td>{a.water ? `${WATER_ASSESSMENT_LABELS[a.water]}${a.confidence ? ` (${CONFIDENCE_LABELS[a.confidence]})` : ''}` : '—'}</td>
                <td className="small">{reason(a)}</td>
              </tr>
            ) })}
          </tbody>
        </table>
      )}

      <details className="explain">
        <summary>Bu değerlendirme nasıl yapılıyor?</summary>
        <ul>
          <li>
            <strong>Yaprak alanı ve klorofil</strong> ESA'nın Sentinel-2 için yayımladığı biyofiziksel modelle
            hesaplanır (8 bant ve güneş/bakış açıları). Model ürüne özel değildir; {CROP_LABELS[crop].toLocaleLowerCase('tr-TR')}{' '}
            yapraklarının duruşu ({LEAF_ANGLE[crop]}) nedeniyle değerler bir hata payı taşır. Saha ölçümüyle
            kalibre edilene kadar mutlak değerlerden çok <strong>değişime</strong> bakılır.
          </li>
          <li>
            <strong>Yaprak azalıyor mu, sararıyor mu?</strong> Son gözlemlerin ortalamasına göre yaprak alanı
            belirgin düştüyse yaprak kaybı (dolu, yatma, zararlı, olgunlaşma); yaprak alanı yerinde ama yaprak
            başına klorofil düştüyse sararma (azot eksikliği, hastalık, erken olgunlaşma).
          </li>
          <li>
            <strong>Su:</strong> Uydu iki ayrı işarete bakar: yaprak suyu ve yeşilliğine göre beklenen nem. İkisi
            de tarlanın kendi stressiz günlerine göre düşükse "uydu kuru" der. Bu, toprağın su dengesiyle (FAO-56)
            karşılaştırılır: ikisi aynı şeyi söylüyorsa su stresi; yalnızca uydu kuru diyorsa sebep başka olabilir
            (tarlaya bak); yalnızca su dengesi kuru diyorsa hesap kaçırılan bir yağışı ya da toprağı yanlış
            biliyor olabilir.
          </li>
          <li>
            <strong>Değerlendirilmeyen günler:</strong> bitki küçükken, sararmadan sonra ve ürüne özel dönemlerde
            (kanola çiçeklenmesi, mısır püskülü, ayçiçeği tablası) yansıma bitkinin durumundan başka sebeplerle
            değiştiği için uyarı verilmez.
          </li>
        </ul>
      </details>
    </div>
  )
}

/** A short justification from the numbers of the assessment. */
function period(r: FlagRun): string {
  if (r.from === r.to) return formatDate(r.from)
  const [f, t] = [formatDate(r.from), formatDate(r.to)]
  const sameYear = r.from.slice(0, 4) === r.to.slice(0, 4)
  return `${sameYear ? f.replace(/ \d{4}$/, '') : f} – ${t} (${r.count} gözlem)`
}

/** The justification of the latest observation (the most current state of the period). */
function reason(a: Assessment): string {
  const d = a.details as Record<string, number | boolean | null | undefined>
  const parts: string[] = []
  const pct = (x: unknown) => `%${formatNumber(Math.abs(Number(x)) * 100)}`
  if (a.canopy === 'yaprak_kaybi' && d.lai_change != null) parts.push(`yaprak alanı önceki gözlemlere göre ${pct(d.lai_change)} düştü`)
  if (a.canopy === 'sararma' && d.cab_change != null) parts.push(`yaprak klorofili ${pct(d.cab_change)} düştü, yaprak alanı yerinde`)
  if (a.water === 'su_stresi' || a.water === 'kontrol') {
    if (d.cw_anom != null) parts.push(`yaprak suyu stressiz günlerin ${pct(d.cw_anom)} altında`)
    parts.push(a.water === 'su_stresi' ? 'su dengesi de stres gösteriyor' : 'ama su dengesi toprakta su olduğunu söylüyor')
  }
  if (a.water === 'model_kuru') parts.push('su dengesi stres diyor ama bitkide su kaybı görünmüyor')
  return parts.join('; ')
}

interface SmallProps {
  c: ChartColors
  data: { t: number; lai: number | null; cab: number | null }[]
  window: { from: string; to: string }
  markers: FlagRun[]
  selectedDay: string | null
  onSelectDay: (day: string) => void
  dataKey: 'lai' | 'cab'
  color: string
  title: string
  sub: string
  unit: string
  digits: number
}

/** A single measure, a single axis: leaf area and chlorophyll as two separate small charts, stacked on the same time axis. */
function SmallChart({ c, data, window, markers, selectedDay, onSelectDay, dataKey, color, title, sub, unit, digits }: SmallProps) {
  const rows = data.filter((d) => d[dataKey] != null)
  return (
    <figure className="small-chart">
      <figcaption><strong>{title}</strong> <span className="muted small">({unit}) · {sub}</span></figcaption>
      <ResponsiveContainer width="100%" height={170}>
        <ComposedChart data={rows} margin={chartMargin}
                       onClick={(s) => { const t = Number((s as { activeLabel?: number }).activeLabel); if (Number.isFinite(t)) onSelectDay(timeToDay(t)) }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis {...timeAxis(dayToTime(window.from), dayToTime(window.to), c)} />
          <YAxis {...valueAxis(c)} tickFormatter={(v: number) => formatNumber(v, dataKey === 'lai' ? 0 : 0)} />
          <Tooltip {...tooltipStyle(c)} labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
                   formatter={(v) => [`${formatNumber(Number(v), digits)} ${unit}`, title]} />
          {markers.map((r) => {
            const col = r.canopy === 'yaprak_kaybi' ? c.critical : c.warning
            return (
              <ReferenceArea key={r.from} x1={dayToTime(r.from) - 432e5} x2={dayToTime(r.to) + 432e5} ifOverflow="hidden"
                             fill={col} fillOpacity={0.18} stroke={col} strokeOpacity={0.6}
                             label={dataKey === 'lai' ? markerLabel(r.canopy === 'yaprak_kaybi' ? 'yaprak azaldı' : 'sarardı', c.ink2) : undefined} />
            )
          })}
          {selectedDay && <ReferenceLine x={dayToTime(selectedDay)} stroke={c.ink} strokeOpacity={0.6} />}
          <Line dataKey={dataKey} name={title} stroke={color} strokeWidth={2} dot={{ r: 2.5, fill: color, stroke: color }}
                isAnimationActive={false} label={endLabel(formatNumber(rows.at(-1)?.[dataKey] ?? null, digits), color, rows.length - 1, c.ink)} />
        </ComposedChart>
      </ResponsiveContainer>
    </figure>
  )
}
