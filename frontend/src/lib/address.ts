import type { NpCity } from '../api'

/** «Іванівка, Одеська обл.»: сіл з однаковою назвою багато, без області посилку не відправити. */
export function cityLabel(c: NpCity): string {
  const area = c.area.trim()
  if (!area) return c.name.trim()
  return `${c.name}, ${area.endsWith('а') ? `${area} обл.` : area}`
}
