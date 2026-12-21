import { describe, expect, it } from 'vitest'
import { normalizeUaPhone } from './phone'

describe('normalizeUaPhone (так само, як на бекенді)', () => {
  it.each(['0671234567', '+380671234567', '380671234567', '+38 (067) 123-45-67', '067-123-45-67'])('%s → +380671234567', (v) => {
    expect(normalizeUaPhone(v)).toBe('+380671234567')
  })
  it.each(['12345', '+1 202 555 0100', '067123456', 'телефон', ''])('%s → null', (v) => {
    expect(normalizeUaPhone(v)).toBeNull()
  })
})
