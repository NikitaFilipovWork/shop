import { describe, expect, it } from 'vitest'
import { discountPercent, formatPrice, pluralUk } from './format'

describe('formatPrice', () => {
  it('групує тисячі нерозривним пробілом і додає ₴', () => {
    expect(formatPrice(2399)).toBe('2\u00a0399\u00a0₴')
  })
  it('малі суми без групування', () => {
    expect(formatPrice(349)).toBe('349\u00a0₴')
  })
  it('копійки показує лише коли вони є', () => {
    expect(formatPrice(99.5)).toBe('99,50\u00a0₴')
    expect(formatPrice(100)).toBe('100\u00a0₴')
  })
})

describe('discountPercent', () => {
  it('рахує знижку й округлює', () => {
    expect(discountPercent(2399, 2899)).toBe(17)
  })
  it('null, якщо старої ціни нема або вона не більша', () => {
    expect(discountPercent(100, null)).toBeNull()
    expect(discountPercent(100, 100)).toBeNull()
  })
})

describe('pluralUk', () => {
  const forms: [string, string, string] = ['товар', 'товари', 'товарів']
  it.each([
    [1, 'товар'],
    [2, 'товари'],
    [4, 'товари'],
    [5, 'товарів'],
    [11, 'товарів'],
    [12, 'товарів'],
    [21, 'товар'],
    [22, 'товари'],
    [0, 'товарів'],
  ])('%i → %s', (n, word) => {
    expect(pluralUk(n, forms)).toBe(word)
  })
})
