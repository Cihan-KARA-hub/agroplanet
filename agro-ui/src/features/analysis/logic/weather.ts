import type { WeatherDay } from '../../../api/types'

export const HOT_DAY_C = 30
export const FROST_C = 0

export interface WeatherStats {
  rainMm: number
  et0Mm: number
  hotDays: number
  frostDays: number
  hasTemps: boolean
  wettestDay: WeatherDay | null
}

export function weatherStats(days: WeatherDay[]): WeatherStats {
  let wettest: WeatherDay | null = null
  let rain = 0, et0 = 0, hot = 0, frost = 0, temps = false
  for (const d of days) {
    rain += d.precipMm
    et0 += d.et0Mm
    if (d.tmaxC != null) { temps = true; if (d.tmaxC >= HOT_DAY_C) hot++ }
    if (d.tminC != null && d.tminC < FROST_C) frost++
    if (!wettest || d.precipMm > wettest.precipMm) wettest = d
  }
  return { rainMm: rain, et0Mm: et0, hotDays: hot, frostDays: frost, hasTemps: temps,
           wettestDay: wettest && wettest.precipMm > 0 ? wettest : null }
}

export interface MonthRow {
  month: string // "2026-05"
  rainMm: number
  et0Mm: number
  avgTmax: number | null
  avgTmin: number | null
  rainyDays: number
}

/** Monthly summary: rain, the atmosphere's water demand (ET₀), mean temperatures. */
export function monthly(days: WeatherDay[]): MonthRow[] {
  const by = new Map<string, WeatherDay[]>()
  for (const d of days) {
    const k = d.day.slice(0, 7)
    by.set(k, [...(by.get(k) ?? []), d])
  }
  return [...by.entries()].map(([month, ds]) => ({
    month,
    rainMm: sum(ds.map((d) => d.precipMm)),
    et0Mm: sum(ds.map((d) => d.et0Mm)),
    avgTmax: avg(ds.map((d) => d.tmaxC)),
    avgTmin: avg(ds.map((d) => d.tminC)),
    rainyDays: ds.filter((d) => d.precipMm >= 1).length,
  }))
}

/** The n days back from the selected day (including that day). */
export function lastDays(days: WeatherDay[], day: string, n: number): WeatherDay[] {
  const end = Date.parse(day)
  const start = end - (n - 1) * 86_400_000
  return days.filter((d) => { const t = Date.parse(d.day); return t >= start && t <= end })
}

function sum(xs: number[]): number {
  return xs.reduce((a, b) => a + b, 0)
}

function avg(xs: (number | null)[]): number | null {
  const v = xs.filter((x): x is number => x != null)
  return v.length ? sum(v) / v.length : null
}
