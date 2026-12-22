/** Назви статусів замовлення для покупця. Самовивіз не «відправляють» — він готовий до видачі. */
const STATUS: Record<string, string> = {
  new: 'Очікує оплати',
  paid: 'Оплачено',
  processing: 'Комплектується',
  shipped: 'Відправлено',
  completed: 'Виконано',
  cancelled: 'Скасовано',
}

type Shown = { status: string; payment_method?: string; delivery: { method: string } }

export const isReadyForPickup = (o: Shown) => o.status === 'shipped' && o.delivery.method === 'pickup'

export const isCod = (o: Shown) => o.payment_method === 'cod'

export function statusText(o: Shown): string {
  if (isReadyForPickup(o)) return 'Готове до видачі'
  if (o.status === 'new' && isCod(o)) return 'Прийнято'
  return STATUS[o.status] ?? o.status
}

/** Для заголовка: «Замовлення №10001 …». */
export function statusTitle(o: Shown): string {
  if (o.status === 'new') return 'прийнято'
  return statusText(o).toLowerCase()
}
