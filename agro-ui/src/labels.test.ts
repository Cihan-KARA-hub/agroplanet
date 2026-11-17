import { describe, expect, it } from 'vitest'
import { formatDate, formatNumber } from './labels'
import { toNumberOrNull, toTextOrNull } from './forms'

describe('biçimlendirme', () => {
  it('tarihi saat dilimi kaymadan Türkçe yazar', () => {
    expect(formatDate('2026-06-27')).toBe('27 Haziran 2026')
    expect(formatDate(null)).toBe('—')
  })

  it('sayıyı Türkçe ayraçlarla yazar', () => {
    expect(formatNumber(75393)).toBe('75.393')
    expect(formatNumber(75.4, 1)).toBe('75,4')
  })

  it('form değerlerini çevirir', () => {
    expect(toNumberOrNull('12,5')).toBe(12.5)
    expect(toNumberOrNull('  ')).toBeNull()
    expect(toNumberOrNull('abc')).toBeNull()
    expect(toTextOrNull('  not ')).toBe('not')
    expect(toTextOrNull('')).toBeNull()
  })
})
