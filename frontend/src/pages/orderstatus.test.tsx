/** Сторінка замовлення говорить про те, що відбувається зараз; «Повторити замовлення»; статуси в «Мої замовлення». */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { loadCart } from '../lib/cart'
import { createdOrder, installFakeApi, orderView } from '../test/fakeApi'
import { renderApp } from '../test/render'

const pickup = { method: 'pickup', city_name: null, warehouse_name: null }
const brief = { id: 11, product_slug: 'riukzak-kite', name: 'Рюкзак шкільний Kite', label: 'Синій / 15 л', price: 2500, old_price: null, stock: 5, image: null }

function open(over: object, variants: object[] = [brief]) {
  const api = installFakeApi((u) => {
    if (u.pathname === `/api/orders/${createdOrder.token}`) return { body: { ...orderView, ...over } }
    if (u.pathname === '/api/variants') return { body: variants }
  })
  renderApp(`/order/${createdOrder.token}`)
  return api
}

describe('сторінка замовлення за статусом', () => {
  it('самовивіз зібрано: можна забирати, а не «відправлено»', async () => {
    open({ status: 'shipped', payment_status: 'success', delivery: pickup })
    expect(await screen.findByRole('heading', { level: 1, name: /готове до видачі/ })).toBeInTheDocument()
    expect(screen.queryByText('Відправлено')).not.toBeInTheDocument()
    const next = screen.getByRole('region', { name: 'Що далі' })
    expect(within(next).getByText(/Заберіть його/)).toBeInTheDocument()
    expect(within(next).queryByText(/зберемо/)).not.toBeInTheDocument()
  })

  it('відправлено: більше не обіцяємо відправити', async () => {
    open({ status: 'shipped', payment_status: 'success', ttn: '20450012345678' })
    const next = await screen.findByRole('region', { name: 'Що далі' })
    expect(within(next).getByText(/Отримайте посилку/)).toBeInTheDocument()
    expect(within(next).queryByText(/Ми відправимо/)).not.toBeInTheDocument()
  })

  it('виконано: «що далі» вже не потрібне', async () => {
    open({ status: 'completed', payment_status: 'success' })
    expect(await screen.findByRole('heading', { level: 1, name: /виконано/ })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Що далі' })).not.toBeInTheDocument()
  })

  it('скасовано: пояснюємо і пропонуємо замовити знову', async () => {
    open({ status: 'cancelled' })
    expect(await screen.findByRole('heading', { level: 1, name: /скасовано/ })).toBeInTheDocument()
    expect(screen.getByText(/Замовлення скасовано/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Повторити замовлення' })).toBeInTheDocument()
  })
})

describe('повторити замовлення', () => {
  const items = [
    { variant_id: 11, product_name: 'Рюкзак шкільний Kite', variant_label: 'Синій / 15 л', price: 2399, qty: 2 },
    { variant_id: 77, product_name: 'Пенал', variant_label: '', price: 100, qty: 1 },
    { variant_id: null, product_name: 'Знятий з продажу', variant_label: '', price: 100, qty: 1 },
  ]

  it('кладе в кошик те, що є, за актуальною ціною і каже, чого немає', async () => {
    open({ status: 'completed', items })
    await userEvent.click(await screen.findByRole('button', { name: 'Повторити замовлення' }))

    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/cart'))
    expect(loadCart()).toMatchObject([{ variantId: 11, qty: 2, price: 2500, variantLabel: 'Синій / 15 л' }])
    expect(await screen.findByText(/Не додали.*Пенал.*Знятий з продажу/)).toBeInTheDocument()
  })

  it('нічого не лишилось — кажемо про це і не ведемо в порожній кошик', async () => {
    open({ status: 'completed', items: [items[1]] }, [])
    await userEvent.click(await screen.findByRole('button', { name: 'Повторити замовлення' }))
    expect(await screen.findByText(/товарів уже немає в наявності/)).toBeInTheDocument()
    expect(loadCart()).toEqual([])
  })
})

describe('мої замовлення: статуси', () => {
  it('видно статус кожного замовлення без переходу всередину', async () => {
    localStorage.setItem(
      'orders',
      JSON.stringify([
        { number: '10002', token: 'gone', total: 100, created: '2026-12-22T10:00:00Z' },
        { number: '10001', token: createdOrder.token, total: 4798, created: '2026-12-21T10:00:00Z' },
      ]),
    )
    installFakeApi()
    renderApp('/orders')
    const list = await screen.findByRole('list', { name: 'Замовлення' })
    expect(await within(list).findByText('Очікує оплати')).toBeInTheDocument()
    expect(within(list).getByRole('link', { name: /№10002/ })).toBeInTheDocument()
  })
})
