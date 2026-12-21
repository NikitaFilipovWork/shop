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

export type CartAction =
  | { type: 'add'; item: CartItem }
  | { type: 'setQty'; variantId: number; qty: number }
  | { type: 'remove'; variantId: number }
  | { type: 'clear' }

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
  }
}

export const cartTotal = (items: CartItem[]) => items.reduce((sum, i) => sum + i.price * i.qty, 0)
export const cartCount = (items: CartItem[]) => items.reduce((sum, i) => sum + i.qty, 0)

const KEY = 'cart'

export function saveCart(items: CartItem[]): void {
  localStorage.setItem(KEY, JSON.stringify(items))
}

export function loadCart(): CartItem[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(data) ? (data as CartItem[]) : []
  } catch {
    return []
  }
}
