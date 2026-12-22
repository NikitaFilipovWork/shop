import { screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { saveCart } from '../lib/cart'
import { installFakeApi } from '../test/fakeApi'
import { renderApp } from '../test/render'

afterEach(() => vi.unstubAllEnvs())

describe('тестова версія', () => {
  it('попереджає, що замовлення не виконуються', async () => {
    vi.stubEnv('VITE_DEMO', '1')
    installFakeApi()
    renderApp('/')
    expect(await screen.findByText(/Тестова версія/)).toHaveTextContent('замовлення не виконуються')
  })

  it('на справжньому сайті попередження немає', async () => {
    installFakeApi()
    renderApp('/')
    await screen.findByRole('contentinfo')
    expect(screen.queryByText(/Тестова версія/)).not.toBeInTheDocument()
  })

  it('контакти: телефон, за яким можна подзвонити, й адреса', async () => {
    installFakeApi()
    renderApp('/contacts')
    await screen.findByRole('heading', { level: 1, name: 'Контакти' })
    expect(screen.getAllByRole('link', { name: '+38 (050) 311-07-77' })[0]).toHaveAttribute('href', 'tel:+380503110777')
    expect(screen.getByText(/Андрія Малишка, 3а, «Дитячий світ», 2 поверх/)).toBeInTheDocument()
  })
})

describe('тестова оплата', () => {
  const cart = () =>
    saveCart([{ variantId: 11, productSlug: 'riukzak-kite', name: 'Рюкзак', variantLabel: '', price: 100, image: null, stock: 3, qty: 1 }])

  it('на тестовому сайті попереджає, що гроші не спишуться', async () => {
    vi.stubEnv('VITE_DEMO', '1')
    installFakeApi()
    cart()
    renderApp('/checkout')
    expect(await screen.findByText(/Тестова оплата: гроші не списуються/)).toBeInTheDocument()
    expect(screen.getAllByText(/LiqPay/).length).toBeGreaterThan(0)
  })

  it('на справжньому сайті такого напису немає', async () => {
    installFakeApi()
    cart()
    renderApp('/checkout')
    await screen.findByRole('radio', { name: /Карткою онлайн/ })
    expect(screen.queryByText(/Тестова оплата/)).not.toBeInTheDocument()
  })

  it('значків Visa й Apple Pay немає, поки оплату карткою не підключено', async () => {
    installFakeApi((u) => (u.pathname === '/api/payments/methods' ? { body: { online: false, cod: true } } : undefined))
    renderApp('/')
    await screen.findByText('Оплата при отриманні')
    expect(screen.queryByRole('list', { name: 'Способи оплати' })).not.toBeInTheDocument()
  })
})
