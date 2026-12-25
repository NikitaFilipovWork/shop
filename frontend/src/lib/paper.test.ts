import { describe, expect, it } from 'vitest'
import { paperFromPixels } from './paper'

const pixels = (...groups: [number, [number, number, number]][]) =>
  new Uint8ClampedArray(groups.flatMap(([n, rgb]) => Array.from({ length: n }, () => [...rgb, 255]).flat()))
const hue = (css: string | null) => Number(/oklch\(\S+ \S+ (\S+)\)/.exec(css ?? '')?.[1])

describe('колір аркуша з фото', () => {
  it('бере відтінок товару, а не білого тла', () => {
    expect(hue(paperFromPixels(pixels([900, [255, 255, 255]], [100, [40, 70, 200]])))).toBeCloseTo(266, -1)
    expect(hue(paperFromPixels(pixels([900, [255, 255, 255]], [100, [240, 140, 60]])))).toBeCloseTo(56, -1)
  })

  it('кілька кольорів — найпомітніший, а не брудна суміш', () => {
    const css = paperFromPixels(pixels([60, [30, 160, 70]], [30, [230, 60, 50]], [10, [250, 210, 40]]))
    expect(hue(css)).toBeGreaterThan(130)
    expect(hue(css)).toBeLessThan(165)
  })

  it('темний товар — густіший аркуш, світлий — ніжніший: сусідні сині не зливаються', () => {
    const tone = (css: string | null) => /oklch\((\S+) (\S+)/.exec(css ?? '')!.slice(1).map(Number)
    const [darkL, darkC] = tone(paperFromPixels(pixels([100, [25, 40, 120]])))
    const [paleL, paleC] = tone(paperFromPixels(pixels([100, [150, 200, 245]])))
    expect(darkL).toBeLessThan(paleL - 0.04)
    expect(darkC).toBeGreaterThan(paleC)
    expect(darkL).toBeGreaterThanOrEqual(0.8) // текст кольору чорнил на аркуші лишається чітким
  })

  it('чорний, сірий або порожній знімок — кольору немає, лишається колір категорії', () => {
    expect(paperFromPixels(pixels([500, [255, 255, 255]], [400, [25, 25, 27]], [10, [40, 70, 200]]))).toBeNull()
    expect(paperFromPixels(pixels([100, [255, 255, 255]]))).toBeNull()
    expect(paperFromPixels(new Uint8ClampedArray([200, 0, 0, 0]))).toBeNull() // прозорий піксель
  })
})
