/** «Повідомити, коли з'явиться» на сторінці товару, якого немає. */
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { backpackDetail, installFakeApi } from '../test/fakeApi'
import { renderApp } from '../test/render'

const open = (notify_available: boolean, status = 204) => {
  const api = installFakeApi((u) => {
    if (u.pathname === '/api/products/riukzak-kite') return { body: { ...backpackDetail, notify_available } }
    if (u.pathname === '/api/variants/12/notify') return { status, body: null }
  })
  renderApp('/product/riukzak-kite?variant=12')
  return api
}
const button = () => screen.findByRole('button', { name: 'Повідомити, коли з’явиться' })

describe('повідомити, коли з’явиться', () => {
  it('записує email на потрібний колір і підтверджує', async () => {
    const api = open(true)
    await button()
    await userEvent.type(screen.getByLabelText('Email для сповіщення'), 'olena@example.com')
    await userEvent.click(await button())
    expect(await screen.findByText(/Надішлемо один лист на olena@example.com/)).toBeInTheDocument()
    const [post] = api.requests.filter((r) => r.method === 'POST')
    expect(post.url.pathname).toBe('/api/variants/12/notify')
    expect(post.body).toEqual({ email: 'olena@example.com' })
  })

  it('email з минулого замовлення вже вписано', async () => {
    localStorage.setItem('customer', JSON.stringify({ email: 'olena@example.com' }))
    open(true)
    await button()
    expect(screen.getByLabelText('Email для сповіщення')).toHaveValue('olena@example.com')
  })

  it('помилка: пояснюємо, введене не губиться', async () => {
    open(true, 429)
    await userEvent.type(await screen.findByLabelText('Email для сповіщення'), 'olena@example.com')
    await userEvent.click(await button())
    expect(await screen.findByRole('alert')).toHaveTextContent(/Не вдалося/)
    expect(screen.getByLabelText('Email для сповіщення')).toHaveValue('olena@example.com')
  })

  it('пошту магазину не налаштовано — не обіцяємо; товар є — не пропонуємо', async () => {
    open(false)
    expect(await screen.findByText(/зазирніть пізніше/)).toBeInTheDocument()
    expect(screen.queryByLabelText('Email для сповіщення')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: /Синій/ }))
    await waitFor(() => expect(screen.queryByText(/зазирніть пізніше/)).not.toBeInTheDocument())
  })
})
