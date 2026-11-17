import type { WaterBalanceDay } from '../../../api/types'

/**
 * FAO-56 su dengesini çiftçinin anlayacağı dile çeviren saf fonksiyonlar.
 *
 * Toprağı bir su deposu gibi düşünüyoruz: kökün ulaştığı derinlikteki toprak en fazla TAW mm
 * kullanılabilir su tutar. Bitki bunun RAW mm'sini zorlanmadan çeker; açık (Dr) RAW'ı geçince
 * su stresi başlar.
 */

export type WaterState = 'rahat' | 'azaliyor' | 'stres'

export interface WaterLevel {
  /** Depoda kalan kullanılabilir su, mm. */
  availableMm: number
  /** Depoda kalan su, deponun yüzdesi (0–100). */
  availablePct: number
  /** Bu seviyenin altında stres başlar (deponun yüzdesi). */
  stressPct: number
  /** Stres başlayana kadar bitkinin daha çekebileceği su, mm (stresteyse 0). */
  untilStressMm: number
  /** Açık stres sınırına ulaştı ama bitki henüz kısmadı (sulanmazsa ertesi gün stres). */
  atLimit: boolean
  state: WaterState
}

/** "Azalıyor" uyarısı: stres sınırına deponun %15'inden daha az kaldığında. */
const WARN_MARGIN_PCT = 15

export function waterLevel(d: WaterBalanceDay): WaterLevel {
  const taw = Math.max(d.tawMm, 1e-6)
  const availableMm = Math.max(0, d.tawMm - d.drMm)
  const availablePct = (availableMm / taw) * 100
  const stressPct = ((d.tawMm - d.rawMm) / taw) * 100
  const untilStressMm = Math.max(0, d.rawMm - d.drMm)
  // Stres kararını motor verir (Ks, FAO-56'da bir önceki günün açığından): açık sınırı bugün
  // geçtiyse bitki ancak yarın zorlanır; o gün "sınırda" sayılır.
  const state: WaterState = d.ks < 1 ? 'stres'
    : availablePct - stressPct < WARN_MARGIN_PCT ? 'azaliyor' : 'rahat'
  return { availableMm, availablePct, stressPct, untilStressMm, atLimit: d.ks >= 1 && d.drMm >= d.rawMm, state }
}

export const WATER_STATE_LABELS: Record<WaterState, string> = {
  rahat: 'Su yeterli',
  azaliyor: 'Su azalıyor',
  stres: 'Su stresi',
}

/** Gün ürün sezonu içinde mi (ekimden hasada). Eski kayıtlarda Kc > 0'a bakılır. */
export function inSeason(d: WaterBalanceDay): boolean {
  return d.inSeason ?? d.kc > 0
}

/** Bitkinin terlemesi ve topraktan buharlaşma, mm. Eski kayıtlarda ayrım yok: hepsi terleme sayılır. */
export function split(d: WaterBalanceDay): { transpiration: number; evaporation: number } {
  const evaporation = d.evapMm ?? 0
  return { transpiration: d.etcAdjMm - evaporation, evaporation }
}

export interface SeasonWaterTotals {
  rainMm: number
  irrigationMm: number
  /** Tarladan giden toplam su (terleme + buharlaşma; stres varsa kısılmış hali). */
  cropUseMm: number
  transpirationMm: number
  evaporationMm: number
  /** Stres olmasaydı tüketeceği su. */
  cropDemandMm: number
  /** Kök bölgesinin altına sızan, bitkinin kullanamadığı su. */
  deepLossMm: number
  /** Bitki yeşilken (sararmadan önce) su stresi çektiği günler: verimi etkileyen stres. */
  stressDays: number
  /** Sararmadan sonra, hasat öncesi kurumada su açığı: normaldir, sulama gerektirmez. */
  dryDownDays: number
  /** Deponun en boş olduğu gün. */
  driest: { day: string; pct: number } | null
}

/**
 * Sezon toplamları. Sezon öncesi/sonrası (Kc = 0) günler tüketime girmez ama yağış girer.
 * `senescence` (uydudan sararma tarihi) verilirse ondan sonraki su açığı stres sayılmaz.
 */
export function seasonTotals(days: WaterBalanceDay[], senescence: string | null = null): SeasonWaterTotals {
  let driest: SeasonWaterTotals['driest'] = null
  const t = { rainMm: 0, irrigationMm: 0, cropUseMm: 0, transpirationMm: 0, evaporationMm: 0, cropDemandMm: 0,
              deepLossMm: 0, stressDays: 0, dryDownDays: 0 }
  for (const d of days) {
    t.rainMm += d.pEffMm
    t.irrigationMm += d.irrigationMm
    t.cropUseMm += d.etcAdjMm
    const sp = split(d)
    t.transpirationMm += sp.transpiration
    t.evaporationMm += sp.evaporation
    t.cropDemandMm += d.etcMm
    t.deepLossMm += d.dpMm
    if (inSeason(d) && d.ks < 1) {
      if (isDryDown(d.day, senescence)) t.dryDownDays++
      else t.stressDays++
    }
    if (inSeason(d)) {
      const pct = waterLevel(d).availablePct
      if (!driest || pct < driest.pct) driest = { day: d.day, pct }
    }
  }
  return { ...t, driest }
}

/** Seçilen güne denk gelen ya da ondan önceki en yakın su dengesi günü. */
export function waterDayOn(days: WaterBalanceDay[], day: string | null): WaterBalanceDay | null {
  if (days.length === 0) return null
  if (!day) return days[days.length - 1]
  let found: WaterBalanceDay | null = null
  for (const d of days) {
    if (d.day <= day) found = d
    else break
  }
  return found ?? days[0]
}

/**
 * Su durumu için gösterilecek gün: seçilen gün sezon dışındaysa (ekim öncesi, hasat sonrası)
 * sezonun ona en yakın günü.
 */
export function cropDayOn(days: WaterBalanceDay[], day: string | null): WaterBalanceDay | null {
  const crop = days.filter(inSeason)
  if (crop.length === 0) return waterDayOn(days, day)
  if (day && day < crop[0].day) return crop[0]
  return waterDayOn(crop, day)
}

/** Sararma tarihinden sonrası: tane dolumu bitti, su açığı verimi etkilemez. */
export function isDryDown(day: string, senescence: string | null): boolean {
  return senescence != null && day > senescence
}
