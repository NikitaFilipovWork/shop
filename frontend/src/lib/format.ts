const NBSP = '\u00a0'

/** 2399 → «2 399 ₴» (пробіли нерозривні, щоб ціна не розривалась на два рядки). */
export function formatPrice(value: number): string {
  const hasKop = Math.round(value * 100) % 100 !== 0
  const [int, frac] = value.toFixed(hasKop ? 2 : 0).split('.')
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP)
  return `${grouped}${frac ? ',' + frac : ''}${NBSP}₴`
}

/** Знижка у відсотках або null. */
export function discountPercent(price: number, oldPrice: number | null | undefined): number | null {
  if (!oldPrice || oldPrice <= price) return null
  return Math.round((1 - price / oldPrice) * 100)
}

/** Українська множина: pluralUk(5, ['товар', 'товари', 'товарів']) → «товарів». */
export function pluralUk(n: number, [one, few, many]: [string, string, string]): string {
  const mod10 = n % 10
  const mod100 = n % 100
  if (mod10 === 1 && mod100 !== 11) return one
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few
  return many
}
