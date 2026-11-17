import { describe, expect, it } from 'vitest'
import type { SeasonAnalysis } from '../../../api/types'
import { onDay, phases, seasonStory, toDay } from './stories'

describe('Türkçe tarih ekleri', () => {
  it('ayın adına göre doğru eki seçer', () => {
    expect(onDay('2026-05-07')).toBe("7 Mayıs'ta")
    expect(onDay('2025-11-20')).toBe("20 Kasım'da")
    expect(onDay('2026-09-03')).toBe("3 Eylül'de")
    expect(onDay('2026-10-01')).toBe("1 Ekim'de")
    expect(onDay('2026-06-19')).toBe("19 Haziran'da")
    expect(toDay('2026-06-17')).toBe("17 Haziran'a")
    expect(toDay('2026-09-17')).toBe("17 Eylül'e")
  })
})

const base = {
  season: { id: 7, fieldId: 11, crop: 'bugday', plantingDate: '2025-11-20', harvestDate: '2026-07-15',
            expectedEnd: null, normalYieldKgDa: 700, actualYieldKgDa: 800, open: false },
  window: { from: '2025-10-21', to: '2026-08-04' },
  summary: { greenUp: '2026-02-03', peak: '2026-05-07', senescence: '2026-06-19', yieldRatio: 0.978 },
  optical: [{ day: '2026-05-17', ndvi: 0.95, lai: 5.39 }, { day: '2026-04-07', ndvi: 0.88, lai: 3.09 }],
  waterBalance: [], weather: [], assessments: [],
} as unknown as SeasonAnalysis

describe('sezonun hikâyesi', () => {
  it('veriden okunur cümleler kurar', () => {
    expect(seasonStory(base)).toEqual([
      "Buğday 20 Kasım'da ekildi, 3 Şubat'ta yeşermeye başladı ve 7 Mayıs'ta en gür hâline geldi.",
      "19 Haziran'da sarardı ve 15 Temmuz'da hasat edildi.",
      "Yaprak alanı en yüksek 5,4 m²/m² oldu (17 Mayıs).",
      'Su eksikliğinden verim kaybı beklenmiyor. Gerçek verim 800 kg/da.',
    ])
  })
  it('evreleri sırayla verir, eksik tarihi atlar', () => {
    expect(phases(base).map((p) => p.key)).toEqual(['cikis', 'buyume', 'dolum', 'olgunlasma'])
    const noSum = { ...base, summary: null } as SeasonAnalysis
    expect(phases(noSum)).toEqual([])
  })
})
