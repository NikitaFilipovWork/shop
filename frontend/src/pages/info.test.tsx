import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { saveCart } from '../lib/cart'
import { installFakeApi } from '../test/fakeApi'
import { renderApp } from '../test/render'

// Сторінки, без яких банк не підключає інтернет-еквайринг.
const PAGES = [
  ['/delivery', 'Доставка і оплата'],
  ['/returns', 'Обмін і повернення'],
  ['/contacts', 'Контакти'],
  ['/offer', 'Публічна оферта'],
  ['/privacy', 'Політика конфіденційності'],
] as const

describe('інформаційні сторінки', () => {
  it.each(PAGES)('%s відкривається', async (path, title) => {
    installFakeApi()
    renderApp(path)
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument()
  })

  it('посилання на всі сторінки є в підвалі', async () => {
    installFakeApi()
    renderApp('/')
    const footer = await screen.findByRole('contentinfo')
    for (const [path, title] of PAGES) {
      expect(within(footer).getByRole('link', { name: title })).toHaveAttribute('href', path)
    }
  })

  it('доставка і оплата: Нова Пошта, самовивіз, monobank', async () => {
    installFakeApi()
    renderApp('/delivery')
    await screen.findByRole('heading', { level: 1, name: 'Доставка і оплата' })
    expect(screen.getAllByText(/Нова Пошта/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Самовивіз/).length).toBeGreaterThan(0)
    expect((await screen.findAllByText(/monobank/)).length).toBeGreaterThan(0)
    expect(screen.queryByText(/LiqPay/)).not.toBeInTheDocument()
  })

  it('оформлення замовлення посилається на оферту', async () => {
    installFakeApi()
    saveCart([{ variantId: 11, productSlug: 'riukzak-kite', name: 'Рюкзак', variantLabel: '', price: 100, image: null, stock: 3, qty: 1 }])
    renderApp('/checkout')
    const link = await screen.findByRole('link', { name: 'умовами оферти' })
    expect(link).toHaveAttribute('href', '/offer')
  })
})
