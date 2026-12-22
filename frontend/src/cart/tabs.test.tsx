/** Дві вкладки магазину: кошик спільний, остання вкладка не затирає чужих змін. */
import { act, render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { saveCart, type CartItem } from '../lib/cart'
import { CartProvider, useCart } from './CartContext'

const item: CartItem = { variantId: 7, productSlug: 'p', name: 'Пенал', variantLabel: '', price: 100, image: null, stock: 5, qty: 2 }

function Count() {
  return <output>{useCart().count}</output>
}

it('товар, доданий в іншій вкладці, одразу з’являється тут', () => {
  render(<CartProvider><Count /></CartProvider>)
  expect(screen.getByRole('status')).toHaveTextContent('0')
  saveCart([item])
  act(() => void window.dispatchEvent(new StorageEvent('storage', { key: 'cart', newValue: JSON.stringify([item]) })))
  expect(screen.getByRole('status')).toHaveTextContent('2')
})
