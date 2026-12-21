import { createContext, useContext, useEffect, useReducer, type ReactNode } from 'react'
import { cartCount, cartReducer, cartTotal, loadCart, saveCart, type CartAction, type CartItem } from '../lib/cart'

type Cart = { items: CartItem[]; count: number; total: number; dispatch: (a: CartAction) => void }

const CartContext = createContext<Cart | null>(null)

export function CartProvider({ children }: { children: ReactNode }) {
  const [items, dispatch] = useReducer(cartReducer, undefined, loadCart)
  useEffect(() => saveCart(items), [items])
  return (
    <CartContext.Provider value={{ items, dispatch, count: cartCount(items), total: cartTotal(items) }}>
      {children}
    </CartContext.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export function useCart(): Cart {
  const cart = useContext(CartContext)
  if (!cart) throw new Error('useCart поза CartProvider')
  return cart
}
