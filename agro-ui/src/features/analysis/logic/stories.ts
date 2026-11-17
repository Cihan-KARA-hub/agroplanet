import type { SeasonAnalysis } from '../../../api/types'
import { CROP_LABELS, formatNumber } from '../../../labels'
import { inSeason, seasonTotals, waterLevel } from './water'
import { monthly, weatherStats } from './weather'

/** "7 Mayıs" (no year: the season title already shows the year). */
export function dayMonth(iso: string | null | undefined): string {
  if (!iso) return '—'
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' })
}

// Suffix according to the month name (vowel harmony and hard consonant): "7 Mayıs'ta", "20 Kasım'da", "Haziran'a kadar".
const LOC = ['ta', 'ta', 'ta', 'da', 'ta', 'da', 'da', 'ta', 'de', 'de', 'da', 'ta']
const DAT = ['a', 'a', 'a', 'a', 'a', 'a', 'a', 'a', 'e', 'e', 'a', 'a']

/** "7 Mayıs'ta" */
export function onDay(iso: string): string {
  return `${dayMonth(iso)}'${LOC[Number(iso.slice(5, 7)) - 1]}`
}

/** "7 Mayıs'a" */
export function toDay(iso: string): string {
  return `${dayMonth(iso)}'${DAT[Number(iso.slice(5, 7)) - 1]}`
}

export interface Phase {
  key: 'cikis' | 'buyume' | 'dolum' | 'olgunlasma'
  label: string
  hint: string
  from: string
  to: string
}

/**
 * The stages of the season, from the dates the satellite found (with general names that do not vary by crop):
 * sowing → green-up: emergence · green-up → peak: growth · peak → yellowing: grain filling · yellowing → harvest: ripening.
 */
export function phases(a: SeasonAnalysis): Phase[] {
  const s = a.season
  const end = s.harvestDate ?? s.expectedEnd ?? a.window.to
  const g = a.summary?.greenUp, p = a.summary?.peak, sen = a.summary?.senescence
  const out: Phase[] = []
  const push = (key: Phase['key'], label: string, hint: string, from: string | null | undefined, to: string | null | undefined) => {
    if (from && to && from < to) out.push({ key, label, hint, from, to })
  }
  push('cikis', 'Çıkış', 'bitki küçük, toprak görünüyor', s.plantingDate, g ?? p)
  push('buyume', 'Büyüme', 'yaprak alanı hızla artıyor', g, p)
  push('dolum', 'Dolum', 'en gür dönem; tane/ürün doluyor', p, sen)
  push('olgunlasma', 'Olgunlaşma', 'bitki kuruyor; su ihtiyacı azalıyor', sen, end)
  return out
}

/** A few sentences telling the season's story: dates, density, water, yield. As much as the data supports. */
export function seasonStory(a: SeasonAnalysis): string[] {
  const s = a.season
  const crop = CROP_LABELS[s.crop]
  const sum = a.summary
  const lines: string[] = []

  const dates = [`${crop} ${onDay(s.plantingDate)} ekildi`]
  if (sum?.greenUp) dates.push(`${onDay(sum.greenUp)} yeşermeye başladı`)
  if (sum?.peak) dates.push(`${onDay(sum.peak)} en gür hâline geldi`)
  lines.push(joinTr(dates) + '.')

  const end = [] as string[]
  if (sum?.senescence) end.push(`${onDay(sum.senescence)} sarardı`)
  if (s.harvestDate) end.push(`${onDay(s.harvestDate)} hasat edildi`)
  if (end.length) lines.push(capitalize(joinTr(end)) + '.')

  const lai = a.optical.filter((o) => o.lai != null)
  if (lai.length) {
    const top = lai.reduce((m, o) => (o.lai! > m.lai! ? o : m))
    lines.push(`Yaprak alanı en yüksek ${formatNumber(top.lai, 1)} m²/m² oldu (${dayMonth(top.day)}).`)
  }

  if (a.waterBalance.length) {
    const t = seasonTotals(a.waterBalance, sum?.senescence ?? null)
    lines.push(t.stressDays === 0
      ? 'Bitki yeşilken su sıkıntısı çekmedi.'
      : `Bitki yeşilken ${t.stressDays} gün su sıkıntısı çekti.`)
  }

  if (sum?.yieldRatio != null) {
    const loss = Math.max(0, 1 - sum.yieldRatio)
    const actual = s.actualYieldKgDa != null ? ` Gerçek verim ${formatNumber(s.actualYieldKgDa)} kg/da.` : ''
    lines.push(loss < 0.03   // below 3% is within the model's margin of error
      ? `Su eksikliğinden verim kaybı beklenmiyor.${actual}`
      : `Su eksikliğinden yaklaşık %${formatNumber(loss * 100)} verim kaybı hesaplanıyor.${actual}`)
  }
  return lines
}

/** The title of the greenness chart. */
export function greennessHeadline(a: SeasonAnalysis): string | null {
  const pts = a.optical.filter((o) => o.ndvi != null)
  if (pts.length < 3) return null
  const top = pts.reduce((m, o) => (o.ndvi! > m.ndvi! ? o : m))
  let h = `Yeşillik ${onDay(top.day)} zirve yaptı (${formatNumber(top.ndvi, 2)})`
  if (a.summary?.senescence) h += `, ${onDay(a.summary.senescence)} yarıya indi`
  return h + '.'
}

/** The title of the leaves section. */
export function leavesHeadline(a: SeasonAnalysis): string | null {
  const done = a.assessments.filter((x) => !x.skipped)
  if (!a.optical.some((o) => o.lai != null)) return null
  const flagged = done.filter((x) => x.canopy === 'sararma' || x.canopy === 'yaprak_kaybi' ||
    x.water === 'su_stresi' || x.water === 'kontrol')
  if (!done.length) return 'Henüz değerlendirilebilen gün yok.'
  return flagged.length === 0
    ? `Değerlendirilen ${done.length} günün hiçbirinde sorun görülmedi.`
    : `Değerlendirilen ${done.length} günde ${flagged.length} uyarı var; gerekçeleri aşağıdaki tabloda.`
}

/** The title of the soil water section. */
export function waterHeadline(a: SeasonAnalysis): string | null {
  const days = a.waterBalance.filter(inSeason)
  if (!days.length) return null
  const firstStress = days.find((d) => d.ks < 1)
  const driest = days.reduce((m, d) => (waterLevel(d).availablePct < waterLevel(m).availablePct ? d : m))
  const low = formatNumber(waterLevel(driest).availablePct)
  return firstStress
    ? `Toprakta su ${toDay(firstStress.day)} kadar yeterliydi; en düşük %${low} (${dayMonth(driest.day)}).`
    : `Toprakta sezon boyunca yeterli su vardı; en düşük %${low} (${dayMonth(driest.day)}).`
}

/** The title of the weather section. */
export function weatherHeadline(a: SeasonAnalysis): string | null {
  if (!a.weather.length) return null
  const st = weatherStats(a.weather)
  const months = monthly(a.weather)
  const wettest = months.reduce((m, r) => (r.rainMm > m.rainMm ? r : m))
  const name = new Date(wettest.month + '-01').toLocaleDateString('tr-TR', { month: 'long' })
  return `Bu dönemde ${formatNumber(st.rainMm)} mm yağış düştü; en yağışlı ay ${name} (${formatNumber(wettest.rainMm)} mm).`
}

function joinTr(parts: string[]): string {
  if (parts.length <= 1) return parts.join('')
  return parts.slice(0, -1).join(', ') + ' ve ' + parts[parts.length - 1]
}

function capitalize(s: string): string {
  return s.charAt(0).toLocaleUpperCase('tr-TR') + s.slice(1)
}
