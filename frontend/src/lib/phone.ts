/** Український номер → +380XXXXXXXXX або null. Те саме правило, що й на бекенді
 *  (backend/app/schemas/orders.py), щоб помилку було видно ще до відправки. */
export function normalizeUaPhone(value: string): string | null {
  if (/[^\d\s()+-]/.test(value)) return null
  let digits = value.replace(/\D/g, '')
  if (digits.length === 10 && digits.startsWith('0')) digits = '38' + digits
  if (digits.length !== 12 || !digits.startsWith('380')) return null
  return '+' + digits
}
