/** Назви статусів замовлення для покупця. Самовивіз не «відправляють» — він готовий до видачі. */
const STATUS: Record<string, string> = {
  new: 'Очікує оплати',
  paid: 'Оплачено',
  processing: 'Комплектується',
  shipped: 'Відправлено',
  completed: 'Виконано',
  cancelled: 'Скасовано',
}

type Shown = { status: string; delivery: { method: string } }

export const isReadyForPickup = (o: Shown) => o.status === 'shipped' && o.delivery.method === 'pickup'

export const statusText = (o: Shown) => (isReadyForPickup(o) ? 'Готове до видачі' : (STATUS[o.status] ?? o.status))

/** Для заголовка: «Замовлення №10001 …». */
export function statusTitle(o: Shown): string {
  if (o.status === 'new') return 'прийнято'
  return statusText(o).toLowerCase()
}
