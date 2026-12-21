/** Контакти покупця з минулого замовлення (лише в цьому браузері). */
import type { NpCity, NpWarehouse } from '../api'

export type SavedCustomer = {
  name: string
  phone: string
  email: string
  method: 'nova_poshta' | 'pickup'
  np: { city: NpCity | null; warehouse: NpWarehouse | null }
}

const KEY = 'customer'
const EMPTY: SavedCustomer = { name: '', phone: '', email: '', method: 'nova_poshta', np: { city: null, warehouse: null } }

export function loadCustomer(): SavedCustomer {
  try {
    const data = JSON.parse(localStorage.getItem(KEY) ?? 'null') as Partial<SavedCustomer> | null
    if (!data || typeof data !== 'object') return EMPTY
    return {
      name: typeof data.name === 'string' ? data.name : '',
      phone: typeof data.phone === 'string' ? data.phone : '',
      email: typeof data.email === 'string' ? data.email : '',
      method: data.method === 'pickup' ? 'pickup' : 'nova_poshta',
      np: data.np && typeof data.np === 'object' ? { city: data.np.city ?? null, warehouse: data.np.warehouse ?? null } : EMPTY.np,
    }
  } catch {
    return EMPTY
  }
}

export function saveCustomer(c: SavedCustomer): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(c))
  } catch {
    // приватний режим браузера — просто не запам'ятовуємо
  }
}
