/** «Кольоровий папір»: аркуш під фото товару — того ж відтінку, що й сам товар.
 *  Фото зняті на білому, тож з mix-blend-mode: multiply біле тло стає кольором аркуша. */

const BINS = 24
const SIZE = 48 // досить, щоб побачити колір, і миттєво навіть на слабкому телефоні

const linear = (v: number) => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4

/** sRGB → oklch: світлість, насиченість, відтінок. */
function oklch(r8: number, g8: number, b8: number): [number, number, number] {
  const r = linear(r8)
  const g = linear(g8)
  const b = linear(b8)
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s
  const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
  return [L, Math.hypot(A, B), (Math.atan2(B, A) * 180) / Math.PI]
}

/** Колір аркуша з пікселів фото; null — товар чорний, сірий чи білий, власного кольору немає. */
export function paperFromPixels(data: Uint8ClampedArray): string | null {
  const bins = Array.from({ length: BINS }, () => ({ weight: 0, x: 0, y: 0 }))
  let body = 0
  let vivid = 0
  let lightness = 0
  for (let i = 0; i < data.length; i += 4) {
    const [r, g, b, a] = [data[i], data[i + 1], data[i + 2], data[i + 3]]
    if (a < 128 || Math.min(r, g, b) > 232) continue // біле тло
    body++
    const [light, chroma, hue] = oklch(r, g, b)
    if (chroma < 0.04) continue
    vivid++
    lightness += light
    const bin = bins[Math.floor(((hue + 360) % 360) / (360 / BINS)) % BINS]
    bin.weight += chroma
    bin.x += chroma * Math.cos((hue * Math.PI) / 180)
    bin.y += chroma * Math.sin((hue * Math.PI) / 180)
  }
  if (vivid === 0 || vivid < body * 0.08) return null
  // Найпомітніший відтінок разом із сусідніми: середнє з усіх кольорів дало б брудний сірий.
  const around = (n: number) => [n - 1, n, n + 1].map((k) => bins[(k + BINS) % BINS])
  const weight = (n: number) => around(n).reduce((sum, b) => sum + b.weight, 0)
  let best = 0
  for (let n = 1; n < BINS; n++) if (weight(n) > weight(best)) best = n
  const x = around(best).reduce((sum, b) => sum + b.x, 0)
  const y = around(best).reduce((sum, b) => sum + b.y, 0)
  const hue = Math.round(((Math.atan2(y, x) * 180) / Math.PI + 360) % 360)
  // Темний товар (0.35) — густіший аркуш, світлий (0.8) — ніжніший.
  const pale = Math.max(0, Math.min(1, (lightness / vivid - 0.35) / 0.45))
  return `oklch(${(0.81 + 0.09 * pale).toFixed(3)} ${(0.105 - 0.04 * pale).toFixed(3)} ${hue})`
}

const known = new Map<string, string | null>()

/** Колір аркуша для вже завантаженого фото. Фото з чужого сайту браузер читати не дає — тоді null. */
export function paperOf(img: HTMLImageElement): string | null {
  const key = img.currentSrc || img.src
  if (!known.has(key)) {
    let color: string | null = null
    try {
      const canvas = document.createElement('canvas')
      canvas.width = canvas.height = SIZE
      const ctx = canvas.getContext('2d', { willReadFrequently: true })
      ctx?.drawImage(img, 0, 0, SIZE, SIZE)
      if (ctx) color = paperFromPixels(ctx.getImageData(0, 0, SIZE, SIZE).data)
    } catch {
      // фото з іншого сайту — лишається колір категорії
    }
    known.set(key, color)
  }
  return known.get(key) ?? null
}
