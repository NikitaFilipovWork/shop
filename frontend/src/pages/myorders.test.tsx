/** Без реєстрації покупець не загубить замовлення: браузер пам'ятає його замовлення. */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { saveCart } from '../lib/cart'
import { createdOrder, installFakeApi, orderView } from '../test/fakeApi'
import { renderApp } from '../test/render'

const location = () => decodeURIComponent(screen.getByTestId('location').textContent ?? '')

async function placeOrder() {
  saveCart([
    { variantId: 11, productSlug: 'riukzak-kite', name: 'Рюкзак', variantLabel: '', price: 2399, image: null, stock: 3, qty: 1 },
  ])
  const view = renderApp('/checkout')
  await userEvent.type(await screen.findByLabelText("Ім'я та прізвище"), 'Олена Петренко')
  await userEvent.type(screen.getByLabelText('Телефон'), '0671234567')
  await userEvent.click(screen.getByRole('radio', { name: /Самовивіз/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
  await waitFor(() => expect(location()).toBe(`/order/${createdOrder.token}`))
  return view
}

describe('мої замовлення', () => {
  it('оформлене замовлення з’являється в «Мої замовлення»', async () => {
    installFakeApi()
    const { unmount } = await placeOrder()
    unmount()

    renderApp('/orders')
    const list = await screen.findByRole('list', { name: 'Замовлення' })
    const link = within(list).getByRole('link', { name: /№10001/ })
    expect(link).toHaveAttribute('href', `/order/${createdOrder.token}`)
    expect(within(list).getByText(/4\s798\s₴/)).toBeInTheDocument()
  })

  it('порожньо — підказка', async () => {
    installFakeApi()
    renderApp('/orders')
    expect(await screen.findByText(/Ви ще нічого не замовляли з цього пристрою/)).toBeInTheDocument()
  })

  it('посилання «Мої замовлення» в шапці з’являється, коли є замовлення', async () => {
    installFakeApi()
    renderApp('/')
    await screen.findByRole('navigation', { name: 'Категорії' })
    expect(screen.queryByRole('link', { name: 'Мої замовлення' })).not.toBeInTheDocument()
    localStorage.setItem('orders', JSON.stringify([{ number: '10001', token: 't', total: 1, created: '2026-12-22T10:00:00Z' }]))
    renderApp('/')
    expect((await screen.findAllByRole('link', { name: 'Мої замовлення' }))[0]).toHaveAttribute('href', '/orders')
  })
})

describe('сторінка замовлення: що далі', () => {
  it('після оплати Новою Поштою — пояснюємо наступні кроки', async () => {
    installFakeApi((u) =>
      u.pathname === `/api/orders/${createdOrder.token}` ? { body: { ...orderView, status: 'paid', payment_status: 'success' } } : undefined,
    )
    renderApp(`/order/${createdOrder.token}`)
    const next = await screen.findByRole('region', { name: 'Що далі' })
    expect(within(next).getByText(/номером накладної/i)).toBeInTheDocument()
  })

  it('самовивіз — чекати повідомлення, що зібрано', async () => {
    installFakeApi((u) =>
      u.pathname === `/api/orders/${createdOrder.token}`
        ? { body: { ...orderView, status: 'paid', payment_status: 'success', delivery: { method: 'pickup', city_name: null, warehouse_name: null } } }
        : undefined,
    )
    renderApp(`/order/${createdOrder.token}`)
    const next = await screen.findByRole('region', { name: 'Що далі' })
    expect(within(next).getByText(/зібране/i)).toBeInTheDocument()
  })
})

describe('пошук у шапці', () => {
  it('поле пошуку показує поточний запит з адреси', async () => {
    installFakeApi()
    renderApp('/catalog?q=пенал')
    expect(await screen.findByRole('searchbox', { name: 'Пошук товарів' })).toHaveValue('пенал')
  })

  it('після переходу в категорію старий запит прибирається', async () => {
    installFakeApi()
    renderApp('/catalog?q=пенал')
    const nav = await screen.findByRole('navigation', { name: 'Категорії' })
    await userEvent.click(await within(nav).findByRole('link', { name: 'Рюкзаки' }))
    expect(screen.getByRole('searchbox', { name: 'Пошук товарів' })).toHaveValue('')
  })
})
