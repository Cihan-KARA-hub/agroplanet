import type { AnalysisImage, OpticalPoint } from '../../../api/types'

export type MapLayer = 'ndvi_map' | 'ndre_map' | 'ndmi_map' | 'lai_map' | 'cab_map'

/** A satellite pass on the timeline: clear (has a map) or cloudy/hazy. */
export interface Pass {
  day: string
  clear: boolean
  point: OpticalPoint
}

/** All passes within the window; days that have a map count as "clear". */
export function passes(optical: OpticalPoint[], images: AnalysisImage[], layer: MapLayer): Pass[] {
  const withImage = new Set(images.filter((i) => i.kind === layer && i.day).map((i) => i.day as string))
  return optical.map((p) => ({ day: p.day, clear: p.ndvi != null && withImage.has(p.day), point: p }))
}

export function clearDays(ps: Pass[]): string[] {
  return ps.filter((p) => p.clear).map((p) => p.day)
}

/** The clear day nearest to the target day (the latest if there is no target). */
export function nearestDay(days: string[], target: string | null): string | null {
  if (days.length === 0) return null
  if (!target) return days[days.length - 1]
  const t = Date.parse(target)
  return days.reduce((best, d) => (Math.abs(Date.parse(d) - t) < Math.abs(Date.parse(best) - t) ? d : best))
}

/** The previous / next clear day; the same day if at the end. */
export function stepDay(days: string[], current: string | null, dir: -1 | 1): string | null {
  if (days.length === 0) return null
  const cur = nearestDay(days, current)!
  const i = days.indexOf(cur) + dir
  return days[Math.min(days.length - 1, Math.max(0, i))]
}

/** Default second day for comparison: the clear day about a month earlier. */
export function defaultCompareDay(days: string[], day: string | null): string | null {
  if (!day) return null
  const target = new Date(Date.parse(day) - 30 * 86_400_000).toISOString().slice(0, 10)
  const before = days.filter((d) => d < day)
  return nearestDay(before.length ? before : days, target)
}

/**
 * Describes a value relative to the season's own peak ("62% of the season peak"). Absolute thresholds
 * (e.g. "NDVI 0.6 = dense green") are not used because they are not calibrated to the region and crop.
 */
export function relativeToPeak(v: number | null | undefined, series: (number | null)[]): string | null {
  const vals = series.filter((x): x is number => x != null)
  if (v == null || vals.length < 3) return null
  const peak = Math.max(...vals)
  if (peak <= 0) return null
  return `sezon zirvesinin %${Math.round((100 * v) / peak)}'i`
}

/** the same colours (0–1) as the RdYlGn scale in the worker. */
const RDYLGN = ['#a50026', '#fdae61', '#ffffbf', '#a6d96a', '#006837']

export function ndviColor(v: number | null): string {
  if (v == null) return '#b0b0b0'
  const x = Math.min(1, Math.max(0, v)) * (RDYLGN.length - 1)
  const i = Math.min(RDYLGN.length - 2, Math.floor(x))
  return mix(RDYLGN[i], RDYLGN[i + 1], x - i)
}

function mix(a: string, b: string, f: number): string {
  const pa = [1, 3, 5].map((k) => parseInt(a.slice(k, k + 2), 16))
  const pb = [1, 3, 5].map((k) => parseInt(b.slice(k, k + 2), 16))
  return '#' + pa.map((v, k) => Math.round(v + (pb[k] - v) * f).toString(16).padStart(2, '0')).join('')
}
