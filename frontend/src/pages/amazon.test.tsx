import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { backpack, backpackDetail, installFakeApi, thermos } from '../test/fakeApi'
import { renderApp } from '../test/render'

const page = (items: unknown[], total = items.length) => ({ body: { items, total, page: 1, page_size: 24 } })
const tree = [
  { id: 1, name: 'Рюкзаки', slug: 'riukzaky', parent_id: null },
  { id: 2, name: 'Канцелярія', slug: 'kantseliariia', parent_id: null },
  { id: 3, name: 'Ручки гелеві', slug: 'ruchky-helevi', parent_id: 2 },
  { id: 4, name: 'Фломастери', slug: 'flomastery', parent_id: 2 },
]
const withTree = (u: URL) => (u.pathname === '/api/categories' ? { body: tree } : undefined)

beforeEach(() => localStorage.clear())

describe('меню категорій', () => {
  it('у шапці лише великі розділи, решта — у «Усі категорії»', async () => {
    installFakeApi(withTree)
    renderApp('/cart')
    const nav = await screen.findByRole('navigation', { name: 'Категорії' })
    expect(await within(nav).findByRole('link', { name: 'Канцелярія' })).toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: 'Ручки гелеві' })).not.toBeInTheDocument()

    const toggle = within(nav).getByRole('button', { name: 'Усі категорії' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(toggle)
    const menu = screen.getByRole('group', { name: 'Усі категорії' })
    expect(within(menu).getByRole('link', { name: 'Ручки гелеві' })).toHaveAttribute('href', '/catalog/ruchky-helevi')

    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('group', { name: 'Усі категорії' })).not.toBeInTheDocument()
    expect(toggle).toHaveFocus()
  })

  it('після вибору категорії меню закривається', async () => {
    installFakeApi(withTree)
    renderApp('/')
    await userEvent.click(await screen.findByRole('button', { name: 'Усі категорії' }))
    await userEvent.click(within(screen.getByRole('group', { name: 'Усі категорії' })).getByRole('link', { name: 'Фломастери' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Фломастери' })).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Усі категорії' })).not.toBeInTheDocument()
  })

  it('розділ показує підкатегорії, а підкатегорія — шлях назад до розділу', async () => {
    installFakeApi(withTree)
    const first = renderApp('/catalog/kantseliariia')
    const subs = await screen.findByRole('navigation', { name: 'Підкатегорії' })
    expect(within(subs).getAllByRole('link').map((a) => a.textContent)).toEqual(['Ручки гелеві', 'Фломастери'])
    first.unmount()

    renderApp('/catalog/flomastery')
    const crumbs = await screen.findByRole('navigation', { name: 'Навігаційний ланцюжок' })
    expect(await within(crumbs).findByRole('link', { name: 'Канцелярія' })).toHaveAttribute('href', '/catalog/kantseliariia')
  })

  it('пошук підказує й категорії', async () => {
    installFakeApi(withTree)
    renderApp('/')
    await userEvent.type(screen.getByRole('searchbox'), 'флом')
    await userEvent.click(await screen.findByRole('option', { name: /Фломастери.*категорія/ }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Фломастери' })).toBeInTheDocument()
  })
})

describe('каталог', () => {
  it('обрані фільтри — плашками, кожен можна зняти', async () => {
    const api = installFakeApi()
    renderApp('/catalog?brand=Kite&color=Синій&stock=1&min=100')
    const chips = await screen.findByRole('group', { name: 'Обрані фільтри' })
    await userEvent.click(within(chips).getByRole('button', { name: 'Прибрати: Kite' }))
    await waitFor(() => expect(api.productCalls().at(-1)!.searchParams.getAll('brand')).toEqual([]))
    expect(api.productCalls().at(-1)!.searchParams.getAll('color')).toEqual(['Синій'])
    await userEvent.click(within(chips).getByRole('button', { name: /Прибрати: від 100/ }))
    await waitFor(() => expect(api.productCalls().at(-1)!.searchParams.get('min_price')).toBeNull())
  })

  it('скидання фільтрів не скидає пошук', async () => {
    const api = installFakeApi()
    renderApp('/catalog?q=рюкзак&brand=Kite')
    await userEvent.click((await screen.findAllByRole('button', { name: 'Скинути фільтри' }))[0])
    await waitFor(() => expect(api.productCalls().at(-1)!.searchParams.get('brand')).toBeNull())
    expect(api.productCalls().at(-1)!.searchParams.get('q')).toBe('рюкзак')
  })

  it('фільтри відповідають пошуку', async () => {
    const api = installFakeApi()
    renderApp('/catalog?q=термос')
    await screen.findByText(thermos.name)
    expect(api.calls.find((u) => u.pathname === '/api/products/filters')!.searchParams.get('q')).toBe('термос')
  })

  it('магазин не відповів: не «нічого не знайдено», а «спробувати ще раз»', async () => {
    let broken = true
    installFakeApi((u) => (u.pathname === '/api/products' && broken ? { status: 502, body: {} } : undefined))
    renderApp('/catalog')
    expect(await screen.findByRole('alert')).toHaveTextContent('Не вдалося завантажити')
    expect(screen.queryByText('Нічого не знайдено')).not.toBeInTheDocument()
    broken = false
    await userEvent.click(screen.getByRole('button', { name: 'Спробувати ще раз' }))
    expect(await screen.findByText(backpack.name)).toBeInTheDocument()
  })

  it('сторінки за номерами; неіснуюча сторінка веде на останню', async () => {
    const api = installFakeApi((u) =>
      u.pathname === '/api/products' ? page(Number(u.searchParams.get('page') ?? 1) <= 3 ? [backpack] : [], 60) : undefined,
    )
    renderApp('/catalog?page=9')
    await waitFor(() => expect(api.productCalls().at(-1)!.searchParams.get('page')).toBe('3'))
    const pager = await screen.findByRole('navigation', { name: 'Сторінки' })
    expect(await within(pager).findByRole('link', { name: 'Сторінка 3' })).toHaveAttribute('aria-current', 'page')
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    await userEvent.click(within(pager).getByRole('link', { name: 'Сторінка 2' }))
    expect(scrollTo).toHaveBeenCalledWith(0, 0) // нова сторінка каталогу — з початку списку
    await waitFor(() => expect(api.productCalls().at(-1)!.searchParams.get('page')).toBe('2'))
  })
})

describe('обране', () => {
  it('сердечко на картці → лічильник у шапці → сторінка «Обране»', async () => {
    const api = installFakeApi((u) => (u.searchParams.get('ids') === '2' ? page([thermos]) : undefined))
    renderApp('/catalog')
    const add = await screen.findByRole('button', { name: `Додати в обране: ${thermos.name}` })
    await userEvent.click(add)
    expect(screen.getByRole('button', { name: `Прибрати з обраного: ${thermos.name}` })).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(screen.getByRole('link', { name: 'Обране: 1' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Обране' })).toBeInTheDocument()
    expect(await screen.findByText(thermos.name)).toBeInTheDocument()
    expect(api.productCalls().at(-1)!.searchParams.get('ids')).toBe('2')

    await userEvent.click(screen.getByRole('button', { name: `Прибрати з обраного: ${thermos.name}` }))
    expect(await screen.findByText(/Тут поки порожньо/)).toBeInTheDocument()
    expect(JSON.parse(localStorage.getItem('favorites')!)).toEqual([])
  })

  it('зіпсована пам’ять браузера не ламає сайт', async () => {
    localStorage.setItem('favorites', '{"a":1}')
    installFakeApi()
    renderApp('/favorites')
    expect(await screen.findByText(/Тут поки порожньо/)).toBeInTheDocument()
  })
})

describe('кількість', () => {
  it('на сторінці товару можна одразу взяти кілька, але не більше, ніж є', async () => {
    installFakeApi()
    renderApp('/product/riukzak-kite')
    const qty = await screen.findByRole('spinbutton', { name: 'Кількість' })
    await userEvent.clear(qty)
    await userEvent.type(qty, '20')
    await userEvent.tab()
    expect(qty).toHaveValue(3)
    await userEvent.click(screen.getByRole('button', { name: 'Менше' }))
    await userEvent.click(screen.getByRole('button', { name: 'Купити' }))
    expect(JSON.parse(localStorage.getItem('cart')!)[0].qty).toBe(2)
  })

  it('у кошику поле можна стерти й вписати нове число', async () => {
    localStorage.setItem('cart', JSON.stringify([
      { variantId: 11, productSlug: 'a', name: 'Ручка', variantLabel: '', price: 10, image: null, stock: 50, qty: 1 },
    ]))
    installFakeApi((u) => (u.pathname === '/api/variants' ? { status: 500, body: {} } : undefined))
    renderApp('/cart')
    const qty = await screen.findByRole('spinbutton', { name: 'Кількість' })
    await userEvent.clear(qty)
    await userEvent.type(qty, '25')
    await userEvent.tab()
    expect(qty).toHaveValue(25)
    expect(screen.getByTestId('cart-total')).toHaveTextContent('250')
  })
})

it('«Разом купують» на сторінці товару', async () => {
  installFakeApi((u) => (u.pathname === `/api/products/${backpackDetail.slug}/together` ? { body: [thermos] } : undefined))
  renderApp('/product/riukzak-kite')
  const block = await screen.findByRole('region', { name: 'Разом купують' })
  expect(within(block).getByText(thermos.name)).toBeInTheDocument()
})
