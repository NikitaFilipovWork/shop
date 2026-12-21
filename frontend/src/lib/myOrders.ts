/** Замовлення, оформлені з цього браузера: щоб покупець без реєстрації не загубив посилання. */
export type MyOrder = { number: string; token: string; total: number; created: string }

const KEY = 'orders'
const MAX = 20

export function loadMyOrders(): MyOrder[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(data)
      ? data.filter((o): o is MyOrder => !!o && typeof o.token === 'string' && typeof o.number === 'string')
      : []
  } catch {
    return []
  }
}

export function rememberOrder(o: MyOrder): void {
  try {
    const rest = loadMyOrders().filter((x) => x.token !== o.token)
    localStorage.setItem(KEY, JSON.stringify([o, ...rest].slice(0, MAX)))
  } catch {
    // приватний режим — не запам'ятовуємо
  }
}
