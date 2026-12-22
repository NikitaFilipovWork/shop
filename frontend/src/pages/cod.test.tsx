import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { saveCart } from '../lib/cart'
import { installFakeApi, orderView } from '../test/fakeApi'
import { renderApp } from '../test/render'

const ORDER = '/order/secret-token-123456789'
const methods = (online: boolean, cod: boolean) =>
  installFakeApi((u) => (u.pathname === '/api/payments/methods' ? { body: { online, cod } } : undefined))
const cart = () =>
  saveCart([{ variantId: 11, productSlug: 'riukzak-kite', name: 'Рюкзак', variantLabel: '', price: 2399, image: null, stock: 3, qty: 1 }])
async function fillAndSubmit() {
  await userEvent.type(await screen.findByRole('textbox', { name: "Ім'я та прізвище" }), 'Олена Петренко')
  await userEvent.type(screen.getByRole('textbox', { name: 'Телефон' }), '067 123 45 67')
  await userEvent.click(screen.getByRole('radio', { name: /Самовивіз/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
}
const viewOrder = (over: object) =>
  installFakeApi((u) => (u.pathname.startsWith('/api/orders/') ? { body: { ...orderView, payment_method: 'cod', ...over } } : undefined))

describe('оплата при отриманні', () => {
  it('покупець обирає спосіб оплати, типово — карткою', async () => {
    const api = methods(true, true)
    cart()
    renderApp('/checkout')
    const group = await screen.findByRole('group', { name: 'Оплата' })
    expect(await within(group).findByRole('radio', { name: /Карткою онлайн/ })).toBeChecked()
    await userEvent.click(within(group).getByRole('radio', { name: /При отриманні/ }))
    await fillAndSubmit()
    await waitFor(() => expect(api.orderPosts()[0].body).toMatchObject({ payment_method: 'cod' }))
  })

  it('онлайн-оплату ще не підключено — лише при отриманні, без згадки про картку онлайн', async () => {
    const api = methods(false, true)
    cart()
    renderApp('/checkout')
    expect(await screen.findByRole('radio', { name: /При отриманні/ })).toBeChecked()
    await waitFor(() => expect(screen.queryByRole('radio', { name: /Карткою онлайн/ })).not.toBeInTheDocument())
    expect(screen.queryByText(/monobank|LiqPay/)).not.toBeInTheDocument()
    await fillAndSubmit()
    await waitFor(() => expect(api.orderPosts()[0].body).toMatchObject({ payment_method: 'cod' }))
  })

  it('сторінка замовлення не просить платити', async () => {
    viewOrder({ status: 'new' })
    renderApp(ORDER)
    expect(await screen.findByText('Прийнято')).toBeInTheDocument()
    expect(screen.getByText(/Менеджер зателефонує/)).toBeInTheDocument()
    expect(screen.getAllByText(/при отриманні/i).length).toBeGreaterThan(0)
    expect(screen.queryByRole('button', { name: /Оплатити/ })).not.toBeInTheDocument()
    expect(screen.queryByText(/скасується/)).not.toBeInTheDocument()
  })

  it('коли замовлення збирають, не пишемо, що оплату отримано', async () => {
    viewOrder({ status: 'processing' })
    renderApp(ORDER)
    expect(await screen.findByText(/Замовлення підтверджено/)).toBeInTheDocument()
    expect(screen.queryByText(/Оплату отримано/)).not.toBeInTheDocument()
  })

  it('сторінка «Доставка і оплата» показує лише доступні способи', async () => {
    methods(false, true)
    renderApp('/delivery')
    expect(await screen.findByText(/^При отриманні/)).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('monobank')).not.toBeInTheDocument())
  })
})
