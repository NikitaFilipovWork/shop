import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { browser } from '../lib/payment'
import { checkoutForm, checkoutRedirect, installFakeApi, orderView } from '../test/fakeApi'
import { renderApp } from '../test/render'

const ORDER = '/order/secret-token-123456789'
let submitted: HTMLFormElement[] = []
let visited: string[] = []

beforeEach(() => {
  submitted = []
  visited = []
  // jsdom не переходить на інші сайти: запам'ятовуємо адресу, куди пішов би браузер.
  vi.spyOn(browser, 'assign').mockImplementation((url: string) => {
    visited.push(url)
  })
  // jsdom не вміє переходити на інший сайт: просто запам'ятовуємо, яку форму відправили б.
  vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(function (this: HTMLFormElement) {
    submitted.push(this)
  })
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

const order = (over: Partial<typeof orderView>) => ({ ...orderView, ...over })

describe('оплата замовлення', () => {
  it('нове замовлення: кнопка «Оплатити» веде на сторінку оплати monobank', async () => {
    const api = installFakeApi()
    renderApp(ORDER)

    await userEvent.click(await screen.findByRole('button', { name: /^Оплатити 4\s798\s₴ карткою$/ }))

    await waitFor(() => expect(visited).toEqual([checkoutRedirect.url]))
    expect(api.paymentPosts()).toHaveLength(1)
    expect(submitted).toHaveLength(0)
  })

  it('запасний варіант LiqPay: відправляємо підписану форму', async () => {
    const api = installFakeApi((url) => (url.pathname.endsWith('/payment') ? { body: checkoutForm } : undefined))
    renderApp(ORDER)

    await userEvent.click(await screen.findByRole('button', { name: /^Оплатити 4\s798\s₴ карткою$/ }))

    await waitFor(() => expect(submitted).toHaveLength(1))
    expect(api.paymentPosts()).toHaveLength(1)
    const form = submitted[0]
    expect(form.method).toBe('post')
    expect(form.action).toBe(checkoutForm.action)
    expect(form.acceptCharset).toBe('utf-8')
    expect((form.elements.namedItem('data') as HTMLInputElement).value).toBe(checkoutForm.data)
    expect((form.elements.namedItem('signature') as HTMLInputElement).value).toBe(checkoutForm.signature)
  })

  it('оплачене замовлення: без кнопки оплати', async () => {
    installFakeApi((url) => (url.pathname.startsWith('/api/orders/') ? { body: order({ status: 'paid', payment_status: 'success' }) } : undefined))
    renderApp(ORDER)

    expect(await screen.findByRole('heading', { name: 'Замовлення №10001 оплачено' })).toBeInTheDocument()
    expect(screen.getByText(/Дякуємо! Оплату отримано/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Оплатити/ })).not.toBeInTheDocument()
  })

  it('невдала оплата: пояснення і повторна спроба', async () => {
    installFakeApi((url, req) =>
      url.pathname.startsWith('/api/orders/') && req.method === 'GET' ? { body: order({ payment_status: 'failure' }) } : undefined,
    )
    renderApp(ORDER)

    expect(await screen.findByText(/Оплата не пройшла/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Спробувати ще раз' }))
    await waitFor(() => expect(visited).toHaveLength(1))
  })

  it('рахунок прострочено: теж пропонуємо оплатити ще раз', async () => {
    installFakeApi((url, req) =>
      url.pathname.startsWith('/api/orders/') && req.method === 'GET' ? { body: order({ payment_status: 'expired' }) } : undefined,
    )
    renderApp(`${ORDER}?payment=1`)

    expect(await screen.findByText(/Оплата не пройшла/)).toBeInTheDocument()
    expect(screen.queryByText(/Перевіряємо оплату/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Спробувати ще раз' })).toBeInTheDocument()
  })

  it('онлайн-оплата вимкнена: повідомлення замість переходу', async () => {
    installFakeApi((url) => (url.pathname.endsWith('/payment') ? { status: 503, body: { detail: 'x' } } : undefined))
    renderApp(ORDER)

    await userEvent.click(await screen.findByRole('button', { name: /Оплатити/ }))

    expect(await screen.findByText(/Онлайн-оплата тимчасово недоступна/)).toBeInTheDocument()
    expect(submitted).toHaveLength(0)
    expect(visited).toHaveLength(0)
  })

  it('платіжний сервіс не відповів: просимо спробувати ще раз', async () => {
    installFakeApi((url) => (url.pathname.endsWith('/payment') ? { status: 502, body: { detail: 'x' } } : undefined))
    renderApp(ORDER)

    await userEvent.click(await screen.findByRole('button', { name: /Оплатити/ }))

    expect(await screen.findByText(/Платіжний сервіс не відповідає/)).toBeInTheDocument()
    expect(visited).toHaveLength(0)
  })

  it('повернення зі сторінки оплати: чекаємо підтвердження, поки статус не зміниться', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let current = order({ payment_status: 'created' })
    const api = installFakeApi((url, req) =>
      url.pathname === '/api/orders/secret-token-123456789' && req.method === 'GET' ? { body: current } : undefined,
    )
    renderApp(`${ORDER}?payment=1`)

    expect(await screen.findByText(/Перевіряємо оплату/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Оплатити/ })).not.toBeInTheDocument()

    current = order({ status: 'paid', payment_status: 'sandbox' })
    await act(() => vi.advanceTimersByTimeAsync(3000))

    expect(await screen.findByRole('heading', { name: 'Замовлення №10001 оплачено' })).toBeInTheDocument()
    expect(api.orderGets().length).toBeGreaterThanOrEqual(2)
  })

  it('повернення зі сторінки оплати без підтвердження: через деякий час знову пропонуємо оплатити', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    installFakeApi((url, req) =>
      url.pathname === '/api/orders/secret-token-123456789' && req.method === 'GET' ? { body: order({ payment_status: 'created' }) } : undefined,
    )
    renderApp(`${ORDER}?payment=1`)
    expect(await screen.findByText(/Перевіряємо оплату/)).toBeInTheDocument()

    // Кожна перевірка планує наступну після відповіді сервера, тож крутимо годинник кроками.
    for (let i = 0; i < 15; i++) await act(() => vi.advanceTimersByTimeAsync(3000))

    expect(await screen.findByText(/Ми ще не отримали підтвердження оплати/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Оплатити/ })).toBeInTheDocument()
  })

  it('збій мережі під час очікування не ховає замовлення', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let calls = 0
    installFakeApi((url, req) => {
      if (url.pathname !== '/api/orders/secret-token-123456789' || req.method !== 'GET') return undefined
      calls++
      if (calls === 2) return { status: 502, body: null }
      return { body: calls >= 3 ? order({ status: 'paid', payment_status: 'success' }) : order({ payment_status: 'created' }) }
    })
    renderApp(`${ORDER}?payment=1`)
    expect(await screen.findByText(/Перевіряємо оплату/)).toBeInTheDocument()

    for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(3000))

    expect(screen.queryByText('Замовлення не знайдено')).not.toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Замовлення №10001 оплачено' })).toBeInTheDocument()
  })

  it('товар розкупили, поки покупець збирався платити: гроші не беремо й пояснюємо', async () => {
    installFakeApi((url) =>
      url.pathname.endsWith('/payment')
        ? { status: 409, body: { detail: { message: 'x', items: [{ label: 'Рюкзак Kite (Синій)', requested: 2, available: 1 }] } } }
        : undefined,
    )
    renderApp(ORDER)

    await userEvent.click(await screen.findByRole('button', { name: /Оплатити/ }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Рюкзак Kite (Синій): залишилось 1 шт, у замовленні 2')
    expect(alert).toHaveTextContent('Гроші не списано')
    expect(visited).toHaveLength(0)
  })

  it('довго немає підтвердження: просимо сервер перевірити в банку', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = installFakeApi((url, req) =>
      url.pathname === '/api/orders/secret-token-123456789' && req.method === 'GET'
        ? { body: url.searchParams.get('check') ? order({ status: 'paid', payment_status: 'success' }) : order({ payment_status: 'created' }) }
        : undefined,
    )
    renderApp(`${ORDER}?payment=1`)
    expect(await screen.findByText(/Перевіряємо оплату/)).toBeInTheDocument()

    for (let i = 0; i < 4; i++) await act(() => vi.advanceTimersByTimeAsync(3000))

    expect(await screen.findByRole('heading', { name: 'Замовлення №10001 оплачено' })).toBeInTheDocument()
    expect(api.orderGets()[0].url.searchParams.get('check')).toBeNull()
  })
})
