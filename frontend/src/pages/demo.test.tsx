import { screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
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
