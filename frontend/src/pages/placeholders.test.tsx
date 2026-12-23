import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SHOP } from '../config'
import { installFakeApi } from '../test/fakeApi'
import { renderApp } from '../test/render'

describe('поки даних магазину немає', () => {
  it.each(['/', '/delivery', '/returns', '/contacts', '/offer', '/privacy', '/product/riukzak-kite'])(
    '%s не показує заглушок у квадратних дужках',
    async (path) => {
      installFakeApi()
      renderApp(path)
      await waitFor(() => expect(screen.getAllByRole('heading').length).toBeGreaterThan(0))
      await waitFor(() => expect(screen.queryByText(/Завантаж/)).not.toBeInTheDocument())
      expect(document.body.textContent).not.toMatch(/\[|\]|undefined|null/)
      expect(document.body.textContent).not.toMatch(/, ,|, \.| ·\s*$/)
    },
  )

  it('контакти: рядків без даних немає, є лише справжні', async () => {
    installFakeApi()
    renderApp('/contacts')
    await screen.findByRole('heading', { level: 1, name: 'Контакти' })
    expect(screen.getByText('Телефон')).toBeInTheDocument()
    for (const label of ['Email', 'Продавець']) expect(screen.queryByText(label)).not.toBeInTheDocument()
  })

  it.each(['/offer', '/privacy'])('%s чесно каже, що це чернетка', async (path) => {
    installFakeApi()
    renderApp(path)
    expect(await screen.findByText(/Чернетка/)).toBeInTheDocument()
  })

  it('порожнє поле — порожній рядок, а не вигаданий факт', () => {
    for (const value of Object.values(SHOP)) expect(String(value)).not.toMatch(/\[/)
  })
})

describe('дані магазину від власника', () => {
  it('контакти: місто й графік', async () => {
    installFakeApi()
    renderApp('/contacts')
    expect(await screen.findByText(/^м\. Київ, вул\. Андрія Малишка, 3а/)).toBeInTheDocument()
    expect(screen.getByText('Щодня 10:00–19:00', { selector: 'dd' })).toBeInTheDocument()
  })

  it('доставка: строк відправки', async () => {
    installFakeApi()
    renderApp('/delivery')
    expect(await screen.findByText(/Відправляємо протягом 1–2 робочих днів\./)).toBeInTheDocument()
  })
})
