import type { WaterBalanceDay } from '../../../api/types'

/**
 * Pure functions that translate the FAO-56 water balance into language a farmer can understand.
 *
 * We think of the soil as a water store: the soil at the depth the roots reach holds at most TAW mm
 * of available water. The plant draws RAW mm of this without difficulty; when the depletion (Dr) exceeds RAW
 * water stress starts.
 */

export type WaterState = 'rahat' | 'azaliyor' | 'stres'

export interface WaterLevel {
  /** Available water left in the store, mm. */
  availableMm: number
  /** Water left in the store, as a percentage of the store (0–100). */
  availablePct: number
  /** Stress starts below this level (percentage of the store). */
  stressPct: number
  /** Water the plant can still draw until stress starts, mm (0 if in stress). */
  untilStressMm: number
  /** The depletion reached the stress limit but the plant has not yet cut back (if not irrigated, stress the next day). */
  atLimit: boolean
  state: WaterState
}

/** "Running low" warning: when less than 15% of the store is left until the stress limit. */
const WARN_MARGIN_PCT = 15

export function waterLevel(d: WaterBalanceDay): WaterLevel {
  const taw = Math.max(d.tawMm, 1e-6)
  const availableMm = Math.max(0, d.tawMm - d.drMm)
  const availablePct = (availableMm / taw) * 100
  const stressPct = ((d.tawMm - d.rawMm) / taw) * 100
  const untilStressMm = Math.max(0, d.rawMm - d.drMm)
  // The stress decision is made by the engine (Ks, in FAO-56 from the previous day's depletion): if the depletion passed the limit
  // today the plant is only stressed tomorrow; that day counts as "at the limit".
  const state: WaterState = d.ks < 1 ? 'stres'
    : availablePct - stressPct < WARN_MARGIN_PCT ? 'azaliyor' : 'rahat'
  return { availableMm, availablePct, stressPct, untilStressMm, atLimit: d.ks >= 1 && d.drMm >= d.rawMm, state }
}

export const WATER_STATE_LABELS: Record<WaterState, string> = {
  rahat: 'Su yeterli',
  azaliyor: 'Su azalıyor',
  stres: 'Su stresi',
}

/** Is the day within the crop season (sowing to harvest). In old records Kc > 0 is checked. */
export function inSeason(d: WaterBalanceDay): boolean {
  return d.inSeason ?? d.kc > 0
}

/** Plant transpiration and evaporation from the soil, mm. Old records have no split: all of it counts as transpiration. */
export function split(d: WaterBalanceDay): { transpiration: number; evaporation: number } {
  const evaporation = d.evapMm ?? 0
  return { transpiration: d.etcAdjMm - evaporation, evaporation }
}

export interface SeasonWaterTotals {
  rainMm: number
  irrigationMm: number
  /** Total water leaving the field (transpiration + evaporation; reduced if there is stress). */
  cropUseMm: number
  transpirationMm: number
  evaporationMm: number
  /** The water it would have consumed without stress. */
  cropDemandMm: number
  /** Water that percolates below the root zone and the plant cannot use. */
  deepLossMm: number
  /** Days when the plant suffered water stress while still green (before yellowing): the stress that affects yield. */
  stressDays: number
  /** Water deficit in the drying out before harvest, after yellowing: normal, does not require irrigation. */
  dryDownDays: number
  /** The day the store was emptiest. */
  driest: { day: string; pct: number } | null
}

/**
 * Season totals. Days before/after the season (Kc = 0) do not enter consumption, but rain does.
 * If `senescence` (the yellowing date from the satellite) is given, the water deficit after it does not count as stress.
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

/** The water balance day that matches the selected day or the nearest one before it. */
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
 * The day to show for the water status: if the selected day is outside the season (before sowing, after harvest)
 * the season's nearest day to it.
 */
export function cropDayOn(days: WaterBalanceDay[], day: string | null): WaterBalanceDay | null {
  const crop = days.filter(inSeason)
  if (crop.length === 0) return waterDayOn(days, day)
  if (day && day < crop[0].day) return crop[0]
  return waterDayOn(crop, day)
}

/** After the yellowing date: grain filling is over, the water deficit does not affect yield. */
export function isDryDown(day: string, senescence: string | null): boolean {
  return senescence != null && day > senescence
}
