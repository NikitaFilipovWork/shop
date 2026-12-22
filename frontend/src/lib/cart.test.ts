import { describe, expect, it, vi } from 'vitest'
import { cartCount, cartReducer, cartTotal, loadCart, saveCart, type CartItem } from './cart'

const kite: CartItem = {
  variantId: 1,
  productSlug: 'riukzak-kite',
  name: 'Рюкзак Kite',
  variantLabel: 'Синій / 15 л',
  price: 2399,
  image: null,
  stock: 3,
  qty: 1,
}
const bottle: CartItem = { ...kite, variantId: 2, productSlug: 'pliashka', name: 'Пляшка', variantLabel: 'М\'ятний', price: 349, stock: 10 }

describe('cartReducer', () => {
  it('додає новий товар', () => {
    expect(cartReducer([], { type: 'add', item: kite })).toEqual([kite])
  })

  it('повторне додавання того ж варіанта збільшує кількість', () => {
    const s = cartReducer([kite], { type: 'add', item: { ...kite, qty: 1 } })
    expect(s).toHaveLength(1)
    expect(s[0].qty).toBe(2)
  })

  it('не дає покласти більше, ніж є на складі', () => {
    let s = cartReducer([], { type: 'add', item: { ...kite, qty: 2 } })
    s = cartReducer(s, { type: 'add', item: { ...kite, qty: 5 } })
    expect(s[0].qty).toBe(3)
  })

  it('setQty змінює кількість у межах 1..stock', () => {
    expect(cartReducer([kite], { type: 'setQty', variantId: 1, qty: 2 })[0].qty).toBe(2)
    expect(cartReducer([kite], { type: 'setQty', variantId: 1, qty: 99 })[0].qty).toBe(3)
    expect(cartReducer([kite], { type: 'setQty', variantId: 1, qty: 0 })[0].qty).toBe(1)
  })

  it('remove прибирає позицію', () => {
    expect(cartReducer([kite, bottle], { type: 'remove', variantId: 1 })).toEqual([bottle])
  })

  it('clear очищує кошик', () => {
    expect(cartReducer([kite, bottle], { type: 'clear' })).toEqual([])
  })
})

describe('підсумки', () => {
  it('сума і кількість', () => {
    const items = [{ ...kite, qty: 2 }, bottle]
    expect(cartTotal(items)).toBe(2 * 2399 + 349)
    expect(cartCount(items)).toBe(3)
  })
})

describe('збереження між візитами', () => {
  it('зберігає і читає з localStorage', () => {
    saveCart([kite])
    expect(loadCart()).toEqual([kite])
  })

  it('зіпсовані дані → порожній кошик', () => {
    localStorage.setItem('cart', '{не json')
    expect(loadCart()).toEqual([])
    localStorage.setItem('cart', '{"a":1}')
    expect(loadCart()).toEqual([])
  })
})

describe('збереження кошика', () => {
  it('приватний режим або переповнена пам’ять браузера не ламають сайт', () => {
    const spy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('QuotaExceededError')
    })
    expect(() => saveCart([])).not.toThrow()
    spy.mockRestore()
  })

  it('зіпсовані записи з пам’яті браузера відкидаємо', () => {
    localStorage.setItem('cart', JSON.stringify([null, { variantId: 1 }, { variantId: 2, name: 'Т', price: 5, stock: 1, qty: 1 }]))
    expect(loadCart().map((i) => i.variantId)).toEqual([2])
  })
})
