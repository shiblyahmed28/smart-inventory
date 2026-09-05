import { describe, expect, it } from 'vitest'
import { formatMoney, formatNumber } from './format'

describe('formatNumber', () => {
  it('uses western digits by default', () => {
    expect(formatNumber(845000)).toBe('845000')
  })

  it('uses bengali digits when opted in', () => {
    expect(formatNumber(845000, true)).toBe('৮৪৫০০০')
  })
})

describe('formatMoney', () => {
  it('groups using south asian lakh convention, not western thousands', () => {
    expect(formatMoney(845000)).toBe('৳ 8,45,000')
  })

  it('groups crores correctly', () => {
    expect(formatMoney(12345678)).toBe('৳ 1,23,45,678')
  })

  it('handles values under one thousand with no grouping', () => {
    expect(formatMoney(500)).toBe('৳ 500')
  })

  it('renders bengali digits when opted in, still with south asian grouping', () => {
    expect(formatMoney(845000, true)).toBe('৳ ৮,৪৫,০০০')
  })

  it('handles negative values', () => {
    expect(formatMoney(-845000)).toBe('৳ -8,45,000')
  })
})
