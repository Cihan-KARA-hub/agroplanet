import type { Assessment, OpticalPoint, WaterBalanceDay, WeatherDay } from '../../api/types'
import { CANOPY_LABELS, CONFIDENCE_LABELS, SKIP_LABELS, WATER_ASSESSMENT_LABELS, formatNumber } from '../../labels'
import { relativeToPeak } from './logic/scenes'
import { WATER_STATE_LABELS, inSeason, waterLevel } from './logic/water'
import { lastDays } from './logic/weather'

interface Props {
  day: string
  point: OpticalPoint | null
  /** All observations of the season: to describe values relative to the season's own peak. */
  season: OpticalPoint[]
  assessment: Assessment | null
  weather: WeatherDay[]
  water: WaterBalanceDay | null
  /** The other day's values in a comparison: to show the difference. */
  versus?: OpticalPoint | null
}

/**
 * The selected day's field at a glance. Values are described not by absolute thresholds ("dense green") but relative to the season's
 * own peak and previous observations: absolute thresholds are not calibrated to the region and crop
 * edilmedi.
 */
export function DayFacts({ day, point, season, assessment, weather, water, versus }: Props) {
  const week = lastDays(weather, day, 7)
  const rain = week.reduce((a, d) => a + d.precipMm, 0)
  const tmax = max(week.map((d) => d.tmaxC))
  const tmin = min(week.map((d) => d.tminC))
  const level = water && inSeason(water) ? waterLevel(water) : null
  const col = (k: keyof OpticalPoint) => season.map((o) => o[k] as number | null)

  return (
    <>
      {assessment && <AssessmentLine a={assessment} />}
      <dl className="facts">
        <Fact label="Yeşillik (NDVI)" value={point?.ndvi} delta={diff(point?.ndvi, versus?.ndvi)}
              text={relativeToPeak(point?.ndvi, col('ndvi'))} />
        {point?.lai != null ? (
          <Fact label="Yaprak alanı" value={point.lai} unit=" m²/m²" delta={diff(point.lai, versus?.lai)}
                text={relativeToPeak(point.lai, col('lai'))} />
        ) : (
          <Fact label="Klorofil (NDRE)" value={point?.ndre} delta={diff(point?.ndre, versus?.ndre)}
                text={relativeToPeak(point?.ndre, col('ndre'))} />
        )}
        {point?.lai != null && (
          <Fact label="Yaprak klorofili" value={point.cab} digits={0} unit=" µg/cm²" delta={diff(point.cab, versus?.cab)}
                text={point.cab == null ? 'bitki henüz küçük, hesaplanmadı' : relativeToPeak(point.cab, col('cab'))} />
        )}
        <Fact label="Bitkideki su (NDMI)" value={point?.ndmi} delta={diff(point?.ndmi, versus?.ndmi)}
              text={relativeToPeak(point?.ndmi, col('ndmi'))} />
        {level && (
          <div className="fact">
            <dt>Topraktaki su (FAO-56)</dt>
            <dd>
              {assessment?.skipped === 'sararma_sonrasi' && level.state !== 'rahat'
                ? <span className="pill pill-azaliyor">Hasat öncesi kuruma</span>
                : <span className={`pill pill-${level.state}`}>{WATER_STATE_LABELS[level.state]}</span>}{' '}
              depo %{formatNumber(level.availablePct)} dolu
            </dd>
          </div>
        )}
        {week.length > 0 && (
          <div className="fact">
            <dt>Son 7 gün hava</dt>
            <dd>
              {rain >= 0.5 ? `${formatNumber(rain)} mm yağış` : 'yağış yok'}
              {tmax != null && ` · en yüksek ${formatNumber(tmax)}°C`}
              {tmin != null && ` · en düşük ${formatNumber(tmin)}°C`}
            </dd>
          </div>
        )}
      </dl>
      {point?.bioLowConfidence && (
        <p className="muted small">Not: bu görüntüde piksellerin çoğu biyofiziksel modelin tanım alanı dışında; yaprak değerleri düşük güvenli.</p>
      )}
    </>
  )
}

/** The day's assessment: leaves, water and confidence. The reason if it was not assessed. */
export function AssessmentLine({ a }: { a: Assessment }) {
  if (a.skipped) {
    return <p className="assessment muted small">Değerlendirme yok: {SKIP_LABELS[a.skipped] ?? a.skipped}.</p>
  }
  const tone = (v: string | null) => (v === 'su_stresi' || v === 'yaprak_kaybi' ? 'stres'
    : v === 'kontrol' || v === 'sararma' || v === 'model_kuru' ? 'azaliyor' : 'rahat')
  return (
    <div className="assessment">
      {a.canopy && <span className={`pill pill-${tone(a.canopy)}`}>{CANOPY_LABELS[a.canopy]}</span>}
      {a.water && <span className={`pill pill-${tone(a.water)}`}>{WATER_ASSESSMENT_LABELS[a.water]}</span>}
      {a.water && a.confidence && <span className="muted small">{CONFIDENCE_LABELS[a.confidence]}</span>}
      {!a.water && a.details?.su === 'referans_yetersiz' && (
        <span className="muted small">su: henüz yeterli stressiz gözlem yok (en az 4 gerekir)</span>
      )}
    </div>
  )
}

function Fact({ label, value, delta, text, unit = '', digits = 2 }:
  { label: string; value: number | null | undefined; delta?: number | null; text?: string | null; unit?: string; digits?: number }) {
  return (
    <div className="fact">
      <dt>{label}</dt>
      <dd>
        <strong>{value != null ? formatNumber(value, digits) + unit : '—'}</strong>
        {delta != null && Math.abs(delta) >= 0.01 && (
          <span className={delta > 0 ? 'delta-up' : 'delta-down'}> {delta > 0 ? '▲' : '▼'} {formatNumber(Math.abs(delta), digits)}</span>
        )}
        {text && <span className="muted"> · {text}</span>}
      </dd>
    </div>
  )
}

function diff(a: number | null | undefined, b: number | null | undefined): number | null {
  return a != null && b != null ? a - b : null
}

function max(xs: (number | null)[]): number | null {
  const v = xs.filter((x): x is number => x != null)
  return v.length ? Math.max(...v) : null
}

function min(xs: (number | null)[]): number | null {
  const v = xs.filter((x): x is number => x != null)
  return v.length ? Math.min(...v) : null
}
