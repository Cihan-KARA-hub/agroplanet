import { describe, expect, it } from 'vitest'
import type { Assessment } from '../../../api/types'
import { flagRuns } from './flags'

const a = (day: string, canopy: string | null, water: string | null, skipped: string | null = null) =>
  ({ day, canopy, water, skipped, confidence: null, details: {}, lai: null, cab: null, cw: null }) as unknown as Assessment

describe('flagRuns', () => {
  it('ardışık aynı uyarıları birleştirir, atlanan günler bölmez', () => {
    const r = flagRuns([
      a('2026-06-01', 'normal', 'normal'),
      a('2026-06-06', 'sararma', 'su_stresi'),
      a('2026-06-08', null, null, 'puskul'),
      a('2026-06-11', 'sararma', 'su_stresi'),
      a('2026-06-16', 'sararma', 'kontrol'),
      a('2026-06-18', 'normal', 'normal'),
      a('2026-06-21', 'sararma', 'kontrol'),
    ])
    expect(r.map((x) => [x.from, x.to, x.count])).toEqual([
      ['2026-06-06', '2026-06-11', 2], ['2026-06-16', '2026-06-16', 1], ['2026-06-21', '2026-06-21', 1]])
  })
  it('anahtar yalnızca yaprak durumuysa su farkı dönemi bölmez', () => {
    const r = flagRuns([a('2026-06-06', 'sararma', 'su_stresi'), a('2026-06-11', 'sararma', 'kontrol')], (x) => String(x.canopy))
    expect(r).toHaveLength(1)
  })
})
