/** Кошик: зберігається в браузері (localStorage), реєстрація не потрібна. */

export type CartItem = {
  variantId: number
  productSlug: string
  name: string
  variantLabel: string // «Синій / 15 л»
  price: number
  image: string | null
  stock: number // скільки є на складі на момент додавання
  qty: number
}

/** Актуальні дані варіанта з магазину (GET /api/variants). */
export type VariantBrief = {
  id: number
  product_slug: string
  name: string
  label: string
  price: number
  old_price: number | null
  stock: number
  image: string | null
}

export type CartAction =
  | { type: 'add'; item: CartItem }
  | { type: 'sync'; variants: VariantBrief[] }
  | { type: 'setQty'; variantId: number; qty: number }
  | { type: 'remove'; variantId: number }
  | { type: 'clear' }
  /** Кошик змінили в іншій вкладці. */
  | { type: 'replace'; items: CartItem[] }

const clamp = (qty: number, stock: number) => Math.max(1, Math.min(qty, stock))

export function cartReducer(state: CartItem[], action: CartAction): CartItem[] {
  switch (action.type) {
    case 'add': {
      const existing = state.find((i) => i.variantId === action.item.variantId)
      if (!existing) return [...state, { ...action.item, qty: clamp(action.item.qty, action.item.stock) }]
      return state.map((i) =>
        i.variantId === action.item.variantId
          ? { ...i, ...action.item, qty: clamp(i.qty + action.item.qty, action.item.stock) }
          : i,
      )
    }
    case 'setQty':
      return state.map((i) => (i.variantId === action.variantId ? { ...i, qty: clamp(action.qty, i.stock) } : i))
    case 'remove':
      return state.filter((i) => i.variantId !== action.variantId)
    case 'clear':
      return []
    case 'replace':
      return action.items
    case 'sync': {
      // Ціни й залишки змінюються після імпорту з Торгсофту: кошик бере актуальні.
      // Товару немає у відповіді (знятий з продажу) — вважаємо, що його немає в наявності.
      const fresh = new Map(action.variants.map((v) => [v.id, v]))
      return state.map((i) => {
        const v = fresh.get(i.variantId)
        if (!v) return { ...i, stock: 0 }
        return {
          ...i,
          productSlug: v.product_slug,
          name: v.name,
          variantLabel: v.label,
          price: v.price,
          image: v.image ?? i.image,
          stock: v.stock,
          qty: v.stock > 0 ? Math.min(i.qty, v.stock) : i.qty,
        }
      })
    }
  }
}

/** Чи можна купити позицію (є на складі). */
export const isAvailable = (i: CartItem) => i.stock > 0

/** Сума лише того, що є в наявності: відсутнє в замовлення не потрапить. */
export const cartTotal = (items: CartItem[]) =>
  items.filter(isAvailable).reduce((sum, i) => sum + i.price * i.qty, 0)
export const cartCount = (items: CartItem[]) => items.reduce((sum, i) => sum + i.qty, 0)

export const CART_KEY = 'cart'

const isItem = (i: unknown): i is CartItem => {
  const x = i as CartItem | null
  return !!x && [x.variantId, x.price, x.stock, x.qty].every(Number.isFinite) && typeof x.name === 'string'
}

export function saveCart(items: CartItem[]): void {
  try {
    localStorage.setItem(CART_KEY, JSON.stringify(items))
  } catch {
    // приватний режим або немає місця — кошик живе, поки відкрита вкладка
  }
}

export function loadCart(): CartItem[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(CART_KEY) ?? '[]')
    return Array.isArray(data) ? data.filter(isItem) : []
  } catch {
    return []
  }
}
