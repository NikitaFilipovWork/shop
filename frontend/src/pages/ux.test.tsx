/** Поведінка «як у великих магазинах»: галерея, швидка покупка, актуальний кошик, заголовки сторінок. */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { saveCart, type CartItem } from '../lib/cart'
import { backpack, backpackDetail, createdOrder, installFakeApi, thermos } from '../test/fakeApi'
import { renderApp } from '../test/render'

const location = () => decodeURIComponent(screen.getByTestId('location').textContent ?? '')

const withPhotos = {
  ...backpackDetail,
  images: [
    { url: '/media/p/1.jpg', variant_id: null },
    { url: '/media/p/2.jpg', variant_id: null },
    { url: '/media/p/black.jpg', variant_id: 12 },
  ],
}

describe('сторінка товару', () => {
  it('галерея: усі фото одразу, перше — велике; на телефоні крапки й стрілки гортають', async () => {
    installFakeApi((u) => (u.pathname === '/api/products/riukzak-kite' ? { body: withPhotos } : undefined))
    renderApp('/product/riukzak-kite')

    const main = await screen.findByRole('img', { name: 'Рюкзак шкільний Kite' })
    expect(main).toHaveAttribute('src', '/media/p/1.jpg')
    expect(screen.getByRole('img', { name: 'Рюкзак шкільний Kite, фото 2' })).toHaveAttribute('src', '/media/p/2.jpg')
    expect(screen.getByRole('img', { name: 'Рюкзак шкільний Kite, фото 3' })).toHaveAttribute('src', '/media/p/black.jpg')
    const dot = (n: number) => screen.getByRole('button', { name: `Фото ${n} з 3` })
    expect(dot(1)).toHaveAttribute('aria-current', 'true')
    expect(screen.queryByRole('button', { name: 'Попереднє фото' })).not.toBeInTheDocument()

    await userEvent.click(dot(2))
    expect(dot(2)).toHaveAttribute('aria-current', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Наступне фото' }))
    expect(dot(3)).toHaveAttribute('aria-current', 'true')
    expect(screen.queryByRole('button', { name: 'Наступне фото' })).not.toBeInTheDocument()
  })

  it('багато фото: на компʼютері спершу шість, решта — за кнопкою', async () => {
    const images = Array.from({ length: 12 }, (_, i) => ({ url: `/media/p/${i}.jpg`, variant_id: null }))
    installFakeApi((u) => (u.pathname === '/api/products/riukzak-kite' ? { body: { ...withPhotos, images } } : undefined))
    const { container } = renderApp('/product/riukzak-kite')
    const all = await screen.findByRole('button', { name: 'Усі фото (12)' })
    expect(container.querySelectorAll('.gallery__item--more')).toHaveLength(5) // перше велике + шість
    await userEvent.click(all)
    expect(container.querySelectorAll('.gallery__item--more')).toHaveLength(0)
    expect(all).not.toBeInTheDocument()
  })

  it('довгий список характеристик згорнуто, щоб кнопка «Купити» лишалася поруч', async () => {
    const specs = Array.from({ length: 20 }, (_, i) => ({ name: `Властивість ${i}`, value: 'так' }))
    installFakeApi((u) => (u.pathname === '/api/products/riukzak-kite' ? { body: { ...withPhotos, specs } } : undefined))
    renderApp('/product/riukzak-kite')
    const more = await screen.findByRole('button', { name: /Усі характеристики/ })
    expect(screen.queryByText('Властивість 19')).not.toBeInTheDocument()
    await userEvent.click(more)
    expect(screen.getByText('Властивість 19')).toBeInTheDocument()
  })

  it('вибір кольору показує фото цього кольору', async () => {
    installFakeApi((u) => (u.pathname === '/api/products/riukzak-kite' ? { body: withPhotos } : undefined))
    renderApp('/product/riukzak-kite')

    await userEvent.click(await screen.findByRole('radio', { name: 'Чорний' }))

    expect(screen.getByRole('img', { name: 'Рюкзак шкільний Kite' })).toHaveAttribute('src', '/media/p/black.jpg')
  })

  it('артикул і характеристики', async () => {
    installFakeApi()
    renderApp('/product/riukzak-kite')

    expect(await screen.findByText('Артикул: K-1')).toBeInTheDocument()
    const specs = screen.getByRole('region', { name: 'Характеристики' })
    expect(within(specs).getByText('Бренд')).toBeInTheDocument()
    expect(within(specs).getByText('Kite')).toBeInTheDocument()
    expect(within(specs).getByText("Об'єм / розмір")).toBeInTheDocument()
    expect(within(specs).getByText('15 л')).toBeInTheDocument()
  })

  it('після «Купити» кнопка стає «В кошику» і веде в кошик', async () => {
    installFakeApi()
    renderApp('/product/riukzak-kite')

    await userEvent.click(await screen.findByRole('button', { name: 'Купити' }))
    await userEvent.click(screen.getByRole('link', { name: 'В кошику' }))

    expect(location()).toBe('/cart')
  })

  it('схожі товари', async () => {
    installFakeApi((u) => (u.pathname === '/api/products/riukzak-kite/related' ? { body: [thermos] } : undefined))
    renderApp('/product/riukzak-kite')

    const related = await screen.findByRole('region', { name: 'Схожі товари' })
    expect(await within(related).findByRole('link', { name: 'Термос 350 мл' })).toBeInTheDocument()
  })

  it('заголовок вкладки браузера — назва товару', async () => {
    installFakeApi()
    renderApp('/product/riukzak-kite')
    await screen.findByRole('heading', { level: 1, name: 'Рюкзак шкільний Kite' })
    await waitFor(() => expect(document.title).toBe('Рюкзак шкільний Kite — купити | store'))
  })
})

describe('картка в каталозі', () => {
  it('товар з одним варіантом можна додати в кошик одразу', async () => {
    installFakeApi((u) =>
      u.pathname === '/api/products'
        ? { body: { items: [{ ...thermos, variant_id: 21 }], total: 1, page: 1, page_size: 24 } }
        : undefined,
    )
    renderApp('/catalog')

    await userEvent.click(await screen.findByRole('button', { name: 'Купити: Термос 350 мл' }))

    expect(screen.getByRole('link', { name: /Кошик · 1/ })).toBeInTheDocument()
    expect(JSON.parse(localStorage.getItem('cart')!)[0]).toMatchObject({ variantId: 21, qty: 1, name: 'Термос 350 мл' })
    expect(location()).toBe('/catalog')
    expect(screen.getByRole('link', { name: 'В кошику: Термос 350 мл' })).toHaveAttribute('href', '/cart')
  })

  it('товар з кількома кольорами — веде на сторінку товару обрати колір', async () => {
    installFakeApi((u) =>
      u.pathname === '/api/products'
        ? { body: { items: [{ ...backpack, variant_id: null }], total: 1, page: 1, page_size: 24 } }
        : undefined,
    )
    renderApp('/catalog')

    expect(await screen.findByRole('link', { name: 'Обрати: Рюкзак шкільний Kite' })).toHaveAttribute(
      'href',
      '/product/riukzak-kite',
    )
  })

  it('заголовок вкладки — назва категорії', async () => {
    installFakeApi()
    renderApp('/catalog/termosy')
    await screen.findByRole('heading', { level: 1, name: 'Термоси' })
    await waitFor(() => expect(document.title).toBe('Термоси | store'))
  })
})

describe('головна', () => {
  it('якщо «популярні» ще не відмічені — показує товари з наявності', async () => {
    const api = installFakeApi((u) =>
      u.pathname === '/api/products' && u.searchParams.get('featured') === 'true'
        ? { body: { items: [], total: 0, page: 1, page_size: 8 } }
        : undefined,
    )
    renderApp('/')

    expect(await screen.findByRole('link', { name: 'Термос 350 мл' })).toBeInTheDocument()
    expect(api.productCalls().some((u) => u.searchParams.get('in_stock') === 'true')).toBe(true)
  })
})

describe('кошик звіряє ціни й наявність', () => {
  const item = (over: Partial<CartItem>): CartItem => ({
    variantId: 11,
    productSlug: 'riukzak-kite',
    name: 'Рюкзак шкільний Kite',
    variantLabel: 'Синій / 15 л',
    price: 2399,
    image: null,
    stock: 3,
    qty: 1,
    ...over,
  })
  const brief = (over: object) => ({
    id: 11,
    product_slug: 'riukzak-kite',
    name: 'Рюкзак шкільний Kite',
    label: 'Синій / 15 л',
    price: 2399,
    old_price: null,
    stock: 3,
    image: null,
    ...over,
  })

  it('нова ціна з магазину замінює стару і покупця попереджають', async () => {
    installFakeApi((u) => (u.pathname === '/api/variants' ? { body: [brief({ price: 2199 })] } : undefined))
    saveCart([item({})])
    renderApp('/cart')

    await waitFor(() => expect(screen.getByTestId('cart-total')).toHaveTextContent('2 199 ₴'))
    expect(screen.getByText(/Ціна змінилася/)).toBeInTheDocument()
  })

  it('товар закінчився — позначений, оформити не можна, поки не прибрати', async () => {
    installFakeApi((u) =>
      u.pathname === '/api/variants'
        ? { body: [brief({ stock: 0 }), brief({ id: 21, product_slug: 'termos-350', name: 'Термос 350 мл', label: '', price: 599 })] }
        : undefined,
    )
    saveCart([item({}), item({ variantId: 21, productSlug: 'termos-350', name: 'Термос 350 мл', variantLabel: '', price: 599 })])
    renderApp('/cart')

    const row = (await screen.findByText('Немає в наявності')).closest('li')!
    expect(within(row).getByRole('link', { name: 'Рюкзак шкільний Kite' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Оформити замовлення' })).not.toBeInTheDocument()
    expect(screen.getByTestId('cart-total')).toHaveTextContent('599 ₴')

    await userEvent.click(within(row).getByRole('button', { name: 'Видалити' }))
    expect(screen.getByRole('link', { name: 'Оформити замовлення' })).toBeInTheDocument()
  })

  it('кількість більша за залишок — зменшуємо до залишку', async () => {
    installFakeApi((u) => (u.pathname === '/api/variants' ? { body: [brief({ stock: 2 })] } : undefined))
    saveCart([item({ qty: 3 })])
    renderApp('/cart')

    await waitFor(() => expect(screen.getByRole('spinbutton', { name: 'Кількість' })).toHaveValue(2))
  })

  it('магазин не відповів — кошик працює як був', async () => {
    installFakeApi((u) => (u.pathname === '/api/variants' ? { status: 502, body: null } : undefined))
    saveCart([item({})])
    renderApp('/cart')

    expect(await screen.findByRole('link', { name: 'Оформити замовлення' })).toBeInTheDocument()
    expect(screen.getByTestId('cart-total')).toHaveTextContent('2 399 ₴')
  })
})

describe('оформлення запам’ятовує контакти', () => {
  it('наступного разу ім’я і телефон уже заповнені', async () => {
    installFakeApi()
    saveCart([
      { variantId: 11, productSlug: 'riukzak-kite', name: 'Рюкзак', variantLabel: '', price: 2399, image: null, stock: 3, qty: 1 },
    ])
    const { unmount } = renderApp('/checkout')
    await userEvent.type(await screen.findByLabelText("Ім'я та прізвище"), 'Олена Петренко')
    await userEvent.type(screen.getByLabelText('Телефон'), '0671234567')
    await userEvent.click(screen.getByRole('radio', { name: /Самовивіз/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
    await waitFor(() => expect(location()).toBe(`/order/${createdOrder.token}`))
    unmount()

    saveCart([
      { variantId: 11, productSlug: 'riukzak-kite', name: 'Рюкзак', variantLabel: '', price: 2399, image: null, stock: 3, qty: 1 },
    ])
    renderApp('/checkout')
    expect(await screen.findByLabelText("Ім'я та прізвище")).toHaveValue('Олена Петренко')
    expect(screen.getByLabelText('Телефон')).toHaveValue('0671234567')
  })
})

describe('фото галереї', () => {
  it('перше вантажиться одразу, решта — коли до них догорнули', async () => {
    const { installFakeApi, backpackDetail: productDetail } = await import('../test/fakeApi')
    installFakeApi((u) =>
      u.pathname === `/api/products/${productDetail.slug}`
        ? {
            body: {
              ...productDetail,
              images: [
                { url: '/media/a.webp', thumb: '/media/thumbs/a.webp', variant_id: null },
                { url: '/media/b.webp', thumb: '/media/thumbs/b.webp', variant_id: null },
              ],
            },
          }
        : undefined,
    )
    const { renderApp } = await import('../test/render')
    const { container } = renderApp(`/product/${productDetail.slug}`)
    const { screen } = await import('@testing-library/react')
    await screen.findByRole('button', { name: 'Фото 2 з 2' })
    const [first, second] = container.querySelectorAll('.gallery img')
    expect(first).toHaveAttribute('src', '/media/a.webp')
    expect(first).not.toHaveAttribute('loading', 'lazy')
    expect(second).toHaveAttribute('src', '/media/b.webp')
    expect(second).toHaveAttribute('loading', 'lazy')
  })
})

describe('липка кнопка покупки', () => {
  it('зʼявляється, коли основна кнопка «Купити» пішла з екрана', async () => {
    const { installFakeApi, backpackDetail } = await import('../test/fakeApi')
    const { renderApp } = await import('../test/render')
    const { screen, act, waitFor, within } = await import('@testing-library/react')
    const userEvent = (await import('@testing-library/user-event')).default
    let notify: (entries: { isIntersecting: boolean }[]) => void = () => {}
    let observing = false
    class FakeIO {
      constructor(cb: (entries: { isIntersecting: boolean }[]) => void) {
        notify = cb
      }
      observe() {
        observing = true
      }
      disconnect() {}
    }
    vi.stubGlobal('IntersectionObserver', FakeIO)
    installFakeApi()
    renderApp(`/product/${backpackDetail.slug}`)
    await screen.findByRole('heading', { level: 1 })
    expect(screen.queryByRole('region', { name: 'Швидка покупка' })).not.toBeInTheDocument()

    await waitFor(() => expect(observing).toBe(true)) // ефект сторінки міг ще не виконатися
    act(() => notify([{ isIntersecting: false }]))
    const bar = screen.getByRole('region', { name: 'Швидка покупка' })
    expect(within(bar).getAllByText(/₴/).length).toBeGreaterThan(0)
    await userEvent.click(within(bar).getByRole('button', { name: 'Купити' }))
    expect(within(bar).getByRole('link', { name: 'В кошику' })).toHaveAttribute('href', '/cart')

    act(() => notify([{ isIntersecting: true }]))
    expect(screen.queryByRole('region', { name: 'Швидка покупка' })).not.toBeInTheDocument()
    vi.unstubAllGlobals()
  })
})

describe('варіант в адресі', () => {
  it('?variant= відкриває потрібний колір, вибір кольору оновлює адресу', async () => {
    installFakeApi()
    renderApp(`/product/${backpackDetail.slug}?variant=12`)
    expect(await screen.findByRole('radio', { name: /Чорний/ })).toBeChecked()

    await userEvent.click(screen.getByRole('radio', { name: /Синій/ }))
    expect(screen.getByTestId('location')).toHaveTextContent(`/product/${backpackDetail.slug}?variant=11`)
  })
})

describe('прокрутка', () => {
  it('нова сторінка відкривається згори; зміна фільтра чи кольору — без стрибка', async () => {
    const scroll = vi.fn()
    vi.stubGlobal('scrollTo', scroll)
    installFakeApi()
    renderApp('/catalog')
    await userEvent.click((await screen.findAllByRole('link', { name: /Рюкзак шкільний Kite/ }))[0])
    await screen.findByRole('heading', { level: 1, name: /Рюкзак шкільний Kite/ })
    expect(scroll).toHaveBeenCalledWith(0, 0)

    scroll.mockClear()
    await userEvent.click(screen.getByRole('radio', { name: /Чорний/ }))
    expect(scroll).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })
})

describe('підвал', () => {
  it('показує способи оплати (банк перевіряє це перед підключенням еквайрингу)', async () => {
    installFakeApi()
    renderApp('/')
    const pay = await screen.findByRole('list', { name: 'Способи оплати' })
    for (const name of ['Visa', 'Mastercard', 'Apple Pay', 'Google Pay']) {
      expect(within(pay).getByRole('img', { name })).toBeInTheDocument()
    }
  })
})

describe('ви переглядали', () => {
  it('товари, які покупець відкривав, — на головній і на сторінці іншого товару', async () => {
    const api = installFakeApi((u) =>
      u.pathname === '/api/products' && u.searchParams.get('ids')
        ? { body: { items: [backpack], total: 1, page: 1, page_size: 24 } }
        : undefined,
    )
    const { unmount } = renderApp(`/product/${backpackDetail.slug}`)
    await screen.findByRole('heading', { level: 1 })
    // на сторінці самого товару його в «Ви переглядали» не показуємо
    expect(screen.queryByRole('region', { name: 'Ви переглядали' })).not.toBeInTheDocument()
    unmount()

    renderApp('/')
    const viewed = await screen.findByRole('region', { name: 'Ви переглядали' })
    expect(within(viewed).getByText(backpack.name)).toBeInTheDocument()
    expect(api.productCalls().some((u) => u.searchParams.get('ids') === String(backpackDetail.id))).toBe(true)
  })

  it('нічого не переглядали — блоку немає', async () => {
    installFakeApi()
    renderApp('/')
    await screen.findAllByText(backpack.name)
    expect(screen.queryByRole('region', { name: 'Ви переглядали' })).not.toBeInTheDocument()
  })
})
