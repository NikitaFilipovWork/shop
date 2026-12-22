import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { saveCart } from '../lib/cart'
import { backpackDetail, installFakeApi } from '../test/fakeApi'
import { renderApp } from '../test/render'

const location = () => decodeURIComponent(screen.getByTestId('location').textContent ?? '')

describe('шапка', () => {
  it('показує категорії з API', async () => {
    installFakeApi()
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Категорії' })
    expect(await within(nav).findByRole('link', { name: 'Рюкзаки' })).toHaveAttribute('href', '/catalog/riukzaky')
  })

  it('пошук веде в каталог із запитом', async () => {
    const api = installFakeApi()
    renderApp('/')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Пошук товарів' }), 'термос{Enter}')
    expect(location()).toBe('/catalog?q=термос')
    await waitFor(() => expect(api.productCalls().some((u) => u.searchParams.get('q') === 'термос')).toBe(true))
  })
})

describe('головна', () => {
  it('показує популярні товари з цінами', async () => {
    const api = installFakeApi()
    renderApp('/')
    const card = (await screen.findByRole('link', { name: 'Рюкзак шкільний Kite' })).closest('article')!
    expect(within(card).getByText('2 399 ₴')).toBeInTheDocument()
    expect(within(card).getByText('2 899 ₴')).toBeInTheDocument()
    expect(within(card).getByText('−17%')).toBeInTheDocument()
    expect(api.productCalls()[0].searchParams.get('featured')).toBe('true')
  })
})

describe('каталог', () => {
  it('категорія: заголовок, кількість і товари', async () => {
    const api = installFakeApi()
    renderApp('/catalog/termosy')
    expect(await screen.findByRole('heading', { level: 1, name: 'Термоси' })).toBeInTheDocument()
    expect(await screen.findByText('1 товар')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Термос 350 мл' })).toBeInTheDocument()
    expect(api.productCalls()[0].searchParams.get('category')).toBe('termosy')
  })

  it('фільтр за кольором оновлює адресу і запит', async () => {
    const api = installFakeApi()
    renderApp('/catalog/riukzaky')
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Синій' }))
    expect(location()).toBe('/catalog/riukzaky?color=Синій')
    await waitFor(() => expect(api.productCalls().at(-1)!.searchParams.getAll('color')).toEqual(['Синій']))
  })

  it('«Лише в наявності» і сортування', async () => {
    const api = installFakeApi()
    renderApp('/catalog')
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Лише в наявності' }))
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Сортування' }), 'price_asc')
    expect(location()).toBe('/catalog?stock=1&sort=price_asc')
    await waitFor(() => {
      const last = api.productCalls().at(-1)!
      expect(last.searchParams.get('in_stock')).toBe('true')
      expect(last.searchParams.get('sort')).toBe('price_asc')
    })
  })

  it('кнопка «Фільтри» показує кількість активних фільтрів і розкриває панель', async () => {
    installFakeApi()
    renderApp('/catalog?color=Синій&stock=1')
    const toggle = await screen.findByRole('button', { name: 'Фільтри · 2' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(toggle)
    expect(screen.getByRole('button', { name: 'Сховати фільтри' })).toHaveAttribute('aria-expanded', 'true')
  })

  it('порожній результат', async () => {
    installFakeApi((u) =>
      u.pathname === '/api/products' ? { body: { items: [], total: 0, page: 1, page_size: 24 } } : undefined,
    )
    renderApp('/catalog?q=ракета')
    expect(await screen.findByText('Нічого не знайдено')).toBeInTheDocument()
  })
})

describe('картка товару', () => {
  it('показує варіанти й ціну', async () => {
    installFakeApi()
    renderApp('/product/riukzak-kite')
    expect(await screen.findByRole('heading', { level: 1, name: 'Рюкзак шкільний Kite' })).toBeInTheDocument()
    expect(screen.getByText('2 399 ₴')).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Синій' })).toBeChecked()
    expect(screen.getByText('Залишилось 3 шт')).toBeInTheDocument()
  })

  it('варіант без залишку купити не можна', async () => {
    installFakeApi()
    renderApp('/product/riukzak-kite')
    await userEvent.click(await screen.findByRole('radio', { name: 'Чорний' }))
    expect(screen.getByText('Немає в наявності')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Купити' })).not.toBeInTheDocument()
  })

  it('«Купити» кладе обраний варіант у кошик', async () => {
    installFakeApi()
    renderApp('/product/riukzak-kite')
    await userEvent.click(await screen.findByRole('button', { name: 'Купити' }))
    expect(screen.getByRole('link', { name: /Кошик · 1/ })).toBeInTheDocument()
    expect(JSON.parse(localStorage.getItem('cart')!)[0]).toMatchObject({ variantId: 11, qty: 1, variantLabel: 'Синій / 15 л' })
  })

  const withDetails = (extra: object) =>
    installFakeApi((url) => (url.pathname === '/api/products/riukzak-kite' ? { body: { ...backpackDetail, ...extra } } : undefined))

  it('галерея: мініатюри перемикають головне фото', async () => {
    withDetails({ images: [{ url: '/media/1.jpg', variant_id: null }, { url: '/media/2.jpg', variant_id: null }] })
    renderApp('/product/riukzak-kite')
    expect(await screen.findByRole('img', { name: 'Рюкзак шкільний Kite' })).toHaveAttribute('src', '/media/1.jpg')
    await userEvent.click(screen.getByRole('button', { name: 'Фото 2 з 2' }))
    expect(screen.getByRole('img', { name: 'Рюкзак шкільний Kite' })).toHaveAttribute('src', '/media/2.jpg')
  })

  it('галерея показує фото обраного кольору, а не чужого', async () => {
    withDetails({ images: [{ url: '/media/blue.jpg', variant_id: 11 }, { url: '/media/black.jpg', variant_id: 12 }] })
    renderApp('/product/riukzak-kite')
    expect(await screen.findByRole('img', { name: 'Рюкзак шкільний Kite' })).toHaveAttribute('src', '/media/blue.jpg')
    expect(screen.queryByRole('button', { name: /^Фото/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: 'Чорний' }))
    expect(screen.getByRole('img', { name: 'Рюкзак шкільний Kite' })).toHaveAttribute('src', '/media/black.jpg')
  })

  it('характеристики, артикул і відео', async () => {
    withDetails({ specs: [{ name: 'Вага, г', value: '790' }], video_url: 'https://www.youtube.com/watch?v=JMey_GsJAs4' })
    renderApp('/product/riukzak-kite')
    expect(await screen.findByRole('heading', { name: 'Характеристики' })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: 'Вага, г 790' })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: 'Артикул K-1' })).toBeInTheDocument()
    expect(screen.getByTitle('Відео: Рюкзак шкільний Kite')).toHaveAttribute('src', 'https://www.youtube-nocookie.com/embed/JMey_GsJAs4')
    expect(screen.getByRole('link', { name: 'Дивитися на YouTube' })).toHaveAttribute('href', 'https://www.youtube.com/watch?v=JMey_GsJAs4')
  })

  it('чуже посилання замість YouTube не вбудовуємо', async () => {
    withDetails({ video_url: 'https://evil.example/watch?v=JMey_GsJAs4' })
    renderApp('/product/riukzak-kite')
    await screen.findByRole('heading', { level: 1 })
    expect(screen.queryByTitle(/^Відео/)).not.toBeInTheDocument()
  })

  it('неіснуючий товар', async () => {
    installFakeApi()
    renderApp('/product/nema')
    expect(await screen.findByText('Товар не знайдено')).toBeInTheDocument()
  })
})

describe('кошик', () => {
  const item = {
    variantId: 11,
    productSlug: 'riukzak-kite',
    name: 'Рюкзак шкільний Kite',
    variantLabel: 'Синій / 15 л',
    price: 2399,
    image: null,
    stock: 2,
    qty: 1,
  }

  it('порожній кошик', async () => {
    installFakeApi()
    renderApp('/cart')
    expect(await screen.findByText('Кошик порожній')).toBeInTheDocument()
  })

  it('змінює кількість у межах залишку і рахує суму', async () => {
    installFakeApi()
    saveCart([item])
    renderApp('/cart')
    const plus = await screen.findByRole('button', { name: 'Більше' })
    await userEvent.click(plus)
    await userEvent.click(plus)
    expect(screen.getByRole('spinbutton', { name: 'Кількість' })).toHaveValue(2)
    expect(screen.getByTestId('cart-total')).toHaveTextContent('4 798 ₴')
  })

  it('видаляє позицію', async () => {
    installFakeApi()
    saveCart([item])
    renderApp('/cart')
    await userEvent.click(await screen.findByRole('button', { name: 'Видалити' }))
    expect(screen.getByText('Кошик порожній')).toBeInTheDocument()
  })
})
