import { describe, expect, it } from 'vitest'
import type { WaterBalanceDay, WeatherDay } from '../../../api/types'
import { cropDayOn, inSeason, seasonTotals, split, waterDayOn, waterLevel } from './water'
import { lastDays, monthly, weatherStats } from './weather'
import { defaultCompareDay, ndviColor, nearestDay, stepDay } from './scenes'

const wb = (day: string, drMm: number, ks = 1, extra: Partial<WaterBalanceDay> = {}): WaterBalanceDay => ({
  day, dap: 1, kc: 1, kcSource: 'uydu', zrM: 1.2, et0Mm: 5, etcMm: 5, etcAdjMm: 5 * ks, pEffMm: 0,
  irrigationMm: 0, dpMm: 0, drMm, rawMm: 100, tawMm: 200, ks, kcb: null, ke: null, evapMm: null, inSeason: null,
  ...extra,
})

describe('waterLevel', () => {
  it('depoyu yüzde olarak ve stres sınırını verir', () => {
    const l = waterLevel(wb('2026-05-01', 50))
    expect(l.availableMm).toBe(150)
    expect(l.availablePct).toBe(75)
    expect(l.stressPct).toBe(50)
    expect(l.untilStressMm).toBe(50)
    expect(l.state).toBe('rahat')
  })
  it('sınıra yaklaşınca uyarır, geçince stres der', () => {
    expect(waterLevel(wb('d', 80)).state).toBe('azaliyor')
    expect(waterLevel(wb('d', 120, 0.8)).state).toBe('stres')
    expect(waterLevel(wb('d', 120, 0.8)).untilStressMm).toBe(0)
    // passed the limit today, the engine has not yet cut back: at the limit
    expect(waterLevel(wb('d', 120, 1)).state).toBe('azaliyor')
    expect(waterLevel(wb('d', 120, 1)).atLimit).toBe(true)
  })
})

describe('seasonTotals', () => {
  it('toplar, stresli günleri ve en kuru günü bulur', () => {
    const t = seasonTotals([
      wb('2026-05-01', 10, 1, { pEffMm: 12 }),
      wb('2026-05-02', 130, 0.7, { irrigationMm: 40, dpMm: 3 }),
      wb('2026-05-03', 0, 1, { kc: 0, pEffMm: 5 }),   // out of season: no consumption, not counted as driest
    ])
    expect(t.rainMm).toBe(17)
    expect(t.irrigationMm).toBe(40)
    expect(t.stressDays).toBe(1)
    expect(t.deepLossMm).toBe(3)
    expect(t.driest?.day).toBe('2026-05-02')
  })
})

describe('waterDayOn', () => {
  const days = [wb('2026-05-01', 1), wb('2026-05-05', 2)]
  it('seçilen gün ya da öncesindeki en yakın günü verir', () => {
    expect(waterDayOn(days, '2026-05-04')?.day).toBe('2026-05-01')
    expect(waterDayOn(days, '2026-06-01')?.day).toBe('2026-05-05')
    expect(waterDayOn(days, null)?.day).toBe('2026-05-05')
  })
})

const w = (day: string, precipMm: number, tmaxC: number | null, tminC: number | null): WeatherDay =>
  ({ day, precipMm, tmaxC, tminC, et0Mm: 4 })

describe('weather', () => {
  const days = [w('2026-01-30', 0, 5, -2), w('2026-02-01', 8, 12, 1), w('2026-02-02', 0, 31, 15)]
  it('yağış, sıcak ve don günlerini sayar', () => {
    const s = weatherStats(days)
    expect(s.rainMm).toBe(8)
    expect(s.hotDays).toBe(1)
    expect(s.frostDays).toBe(1)
    expect(s.wettestDay?.day).toBe('2026-02-01')
  })
  it('aylara böler', () => {
    const m = monthly(days)
    expect(m.map((r) => r.month)).toEqual(['2026-01', '2026-02'])
    expect(m[1].rainyDays).toBe(1)
    expect(m[1].avgTmax).toBe(21.5)
  })
  it('son n günü alır', () => {
    expect(lastDays(days, '2026-02-02', 3).map((d) => d.day)).toEqual(['2026-01-31', '2026-02-01', '2026-02-02']
      .filter((d) => days.some((x) => x.day === d)))
  })
})

describe('scenes', () => {
  const days = ['2026-04-01', '2026-04-20', '2026-05-07']
  it('en yakın günü ve adımları bulur', () => {
    expect(nearestDay(days, '2026-04-18')).toBe('2026-04-20')
    expect(stepDay(days, '2026-04-20', 1)).toBe('2026-05-07')
    expect(stepDay(days, '2026-05-07', 1)).toBe('2026-05-07')
    expect(stepDay(days, '2026-04-01', -1)).toBe('2026-04-01')
  })
  it('karşılaştırma için bir ay öncesini önerir', () => {
    expect(defaultCompareDay(days, '2026-05-07')).toBe('2026-04-01')
  })
  it('NDVI rengini ölçekten verir', () => {
    expect(ndviColor(0)).toBe('#a50026')
    expect(ndviColor(1)).toBe('#006837')
    expect(ndviColor(null)).toBe('#b0b0b0')
  })
})

describe('cropDayOn', () => {
  const days = [wb('2026-04-01', 0, 1, { kc: 0 }), wb('2026-04-02', 5), wb('2026-06-01', 50), wb('2026-07-01', 0, 1, { kc: 0 })]
  it('sezon dışındaki günde sezonun en yakın gününü verir', () => {
    expect(cropDayOn(days, '2026-07-10')?.day).toBe('2026-06-01')
    expect(cropDayOn(days, '2026-03-01')?.day).toBe('2026-04-02')
    expect(cropDayOn(days, '2026-05-01')?.day).toBe('2026-04-02')
  })
})

describe('sararma sonrası', () => {
  it('sararmadan sonraki su açığını stres saymaz', () => {
    const days = [wb('2026-06-10', 130, 0.8), wb('2026-06-20', 130, 0.8), wb('2026-06-21', 130, 0.8)]
    const t = seasonTotals(days, '2026-06-18')
    expect(t.stressDays).toBe(1)
    expect(t.dryDownDays).toBe(2)
    expect(seasonTotals(days).stressDays).toBe(3)
  })
})

describe('çift katsayı', () => {
  it('terleme ve buharlaşmayı ayırır, sezon içini inSeason ile bilir', () => {
    const d = wb('2026-05-01', 10, 1, { etcAdjMm: 5, evapMm: 1.5, kcb: 0.7, ke: 0.3, inSeason: true })
    expect(split(d)).toEqual({ transpiration: 3.5, evaporation: 1.5 })
    expect(inSeason(wb('d', 0, 1, { kc: 0.4, inSeason: false }))).toBe(false)   // evaporation after harvest
    expect(inSeason(wb('d', 0, 1, { kc: 0.4 }))).toBe(true)                     // old record
    const t = seasonTotals([d, d])
    expect(t.transpirationMm).toBe(7)
    expect(t.evaporationMm).toBe(3)
  })
})

describe('relativeToPeak', () => {
  it('sezonun kendi zirvesine göre anlatır, az gözlemde susar', async () => {
    const { relativeToPeak } = await import('./scenes')
    expect(relativeToPeak(0.4, [0.2, 0.8, 0.6])).toBe("sezon zirvesinin %50'i")
    expect(relativeToPeak(0.4, [0.8, null])).toBeNull()
    expect(relativeToPeak(null, [0.2, 0.8, 0.6])).toBeNull()
  })
})
