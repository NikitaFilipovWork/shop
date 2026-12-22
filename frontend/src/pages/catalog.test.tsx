import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { backpack, installFakeApi, thermos } from '../test/fakeApi'
import { renderApp } from '../test/render'

const page = (items: unknown[]) => ({ body: { items, total: items.length, page: 1, page_size: 24 } })

describe('каталог', () => {
  it('різні ціни кольорів: у картці «від»', async () => {
    installFakeApi((u) => (u.pathname === '/api/products' ? page([{ ...backpack, price_from: true }, thermos]) : undefined))
    renderApp('/catalog')
    const card = (await screen.findByText(backpack.name)).closest('article')!
    expect(within(card).getByText('від')).toBeInTheDocument()
    expect(within(card).getByRole('img', { name: /^Кольори: / })).toBeInTheDocument()
    expect(within(screen.getByText(thermos.name).closest('article')!).queryByText('від')).not.toBeInTheDocument()
  })

  it('нічого не знайдено: радимо популярне, а не порожню сторінку', async () => {
    installFakeApi((u) => (u.pathname === '/api/products' && u.searchParams.get('q') ? page([]) : undefined))
    renderApp('/catalog?q=холодильник')
    expect(await screen.findByRole('heading', { name: 'Нічого не знайдено' })).toBeInTheDocument()
    const popular = await screen.findByRole('region', { name: 'Популярні товари' })
    expect(within(popular).getByText(backpack.name)).toBeInTheDocument()
  })

  it('невідома категорія: пояснення замість порожнього заголовка', async () => {
    installFakeApi((u) => (u.pathname === '/api/products' ? page([]) : undefined))
    renderApp('/catalog/nema-takoi')
    expect(await screen.findByRole('heading', { level: 1, name: 'Такої категорії немає' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Усі товари/ })).toHaveAttribute('href', '/catalog')
  })
})
