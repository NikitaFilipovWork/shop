import { expect, it } from 'vitest'
import css from '../index.css?raw'

it('розділ без власного кольору (новий, доданий з адмінки) теж має кольоровий аркуш, а не білий', () => {
  const rule = /\[class\*='tint-'\]\s*\{([^}]*)\}/.exec(css)
  expect(rule?.[1]).toMatch(/background:\s*var\(--paper,\s*#[0-9a-f]{6}\)/)
})
