/** Подменный бэкенд для тестов страниц: отвечает заготовленными данными
 *  и запоминает, какие запросы приходили. */
import { vi } from 'vitest'

export const categories = [
  { id: 1, name: 'Рюкзаки', slug: 'riukzaky', parent_id: null },
  { id: 2, name: 'Термоси', slug: 'termosy', parent_id: null },
]

export const backpack = {
  id: 1,
  slug: 'riukzak-kite',
  name: 'Рюкзак шкільний Kite',
  brand: 'Kite',
  category_slug: 'riukzaky',
  price: 2399,
  old_price: 2899,
  in_stock: true,
  stock: 3,
  colors: [
    { name: 'Синій', hex: '#4C5BD4' },
    { name: 'Чорний', hex: '#2F3640' },
  ],
  image: null,
  is_featured: true,
}

export const thermos = {
  ...backpack,
  id: 2,
  slug: 'termos-350',
  name: 'Термос 350 мл',
  brand: 'Axent',
  category_slug: 'termosy',
  price: 599,
  old_price: null,
  stock: 2,
  colors: [{ name: 'Сірий', hex: '#9AA3B5' }],
}

export const backpackDetail = {
  id: 1,
  slug: 'riukzak-kite',
  name: 'Рюкзак шкільний Kite',
  description: 'Ортопедична спинка.',
  brand: 'Kite',
  category: { name: 'Рюкзаки', slug: 'riukzaky' },
  images: [] as { url: string; variant_id: number | null }[],
  specs: [] as { name: string; value: string }[],
  video_url: null as string | null,
  variants: [
    { id: 11, sku: 'K-1', color: 'Синій', color_hex: '#4C5BD4', size: '15 л', price: 2399, old_price: 2899, stock: 3, in_stock: true },
    { id: 12, sku: 'K-2', color: 'Чорний', color_hex: '#2F3640', size: '15 л', price: 2399, old_price: 2899, stock: 0, in_stock: false },
  ],
}

export const facets = {
  brands: ['GoPack', 'Kite'],
  colors: [
    { name: 'Синій', hex: '#4C5BD4' },
    { name: 'Чорний', hex: '#2F3640' },
  ],
  min_price: 699,
  max_price: 2399,
}

/** Товар для вітрини головної; ціна й варіант — те, що ляже в кошик. */
export const showcaseItem = (variant: number, name: string, price: number, label = '', slug = `p${variant}`) => ({
  ...backpack,
  id: variant,
  slug,
  name,
  price,
  old_price: null,
  image: `/media/thumbs/${variant}.webp`,
  offer: { variant_id: variant, label, price, old_price: null, stock: 3, image: `/media/thumbs/${variant}.webp`, photo: `/media/${variant}.webp` },
})

export const showcase = {
  categories: [
    {
      name: 'Рюкзаки',
      slug: 'riukzaky',
      count: 3,
      items: [
        showcaseItem(100, 'Сумка-бананка', 90),
        showcaseItem(101, 'Рюкзак Зоряний', 1000, 'Синій', 'r1'),
        showcaseItem(102, 'Рюкзак Чорний', 1200),
      ],
    },
    { name: 'Пенали', slug: 'penaly', count: 1, items: [showcaseItem(201, 'Пенал Кіт', 200)] },
    { name: 'Пляшки для води', slug: 'pliashky', count: 1, items: [showcaseItem(301, 'Пляшка Акула', 150)] },
    { name: 'Канцелярія', slug: 'kantseliariia', count: 5, items: [showcaseItem(501, 'Фломастери 12 шт.', 60)] },
    { name: 'Ланчбокси', slug: 'lanchboksy', count: 1, items: [showcaseItem(401, 'Ланчбокс Лис', 100)] },
  ],
}

export type FakeRequest = { url: URL; method: string; body: unknown }
type Handler = (url: URL, req: FakeRequest) => { status?: number; body: unknown } | undefined

export const npCities = [
  { ref: 'city-kyiv', name: 'Київ', area: 'Київська' },
  { ref: 'city-kyivets', name: 'Київець', area: 'Львівська' },
]
export const npWarehouses = [
  { ref: 'wh-1', name: 'Відділення №1: вул. Пирогівський шлях, 135', number: '1', kind: 'branch' },
  { ref: 'pm-5', name: 'Поштомат №5: вул. Хрещатик, 1', number: '5', kind: 'postomat' },
]
export const createdOrder = { number: '10001', token: 'secret-token-123456789', status: 'new', total: 4798 }
export const orderView = {
  number: '10001',
  status: 'new',
  payment_status: null as string | null,
  total: 4798,
  items: [{ product_name: 'Рюкзак шкільний Kite', variant_label: 'Синій / 15 л', price: 2399, qty: 2 }],
  delivery: { method: 'nova_poshta', city_name: 'Київ', warehouse_name: 'Відділення №1: вул. Пирогівський шлях, 135' },
}

/** Відповідь бекенду, коли оплата через monobank: перейти на сторінку оплати. */
export const checkoutRedirect = { kind: 'redirect', url: 'https://pay.mbnk.biz/inv1' }

/** Відповідь бекенду, коли оплата через LiqPay: відправити форму. */
export const checkoutForm = {
  kind: 'form',
  action: 'https://www.liqpay.ua/api/3/checkout',
  data: 'eyJvcmRlcl9pZCI6ICIxMDAwMS1hYiJ9',
  signature: 'c2lnbmF0dXJl',
}

export function installFakeApi(overrides: Handler = () => undefined) {
  const calls: URL[] = []
  const requests: FakeRequest[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://shop.test')
    const req = { url, method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : undefined }
    calls.push(url)
    requests.push(req)
    const custom = overrides(url, req)
    const respond = (body: unknown, status = 200) =>
      new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    if (custom) return respond(custom.body, custom.status)

    const path = url.pathname
    if (path === '/api/categories') return respond(categories)
    if (path === '/api/showcase') return respond({ categories: [] })
    if (path === '/api/products/filters') return respond(facets)
    if (path === '/api/products') {
      const items = url.searchParams.get('category') === 'termosy' ? [thermos] : [backpack, thermos]
      return respond({ items, total: items.length, page: 1, page_size: 24 })
    }
    if (path === '/api/products/riukzak-kite') return respond(backpackDetail)
    if (path === '/api/payments/methods') return respond({ online: true, cod: true })
    if (path === '/api/np/cities') return respond(npCities.filter((c) => c.name.startsWith(url.searchParams.get('q') ?? '')))
    if (path === '/api/np/warehouses') return respond(npWarehouses)
    if (path === '/api/orders' && req.method === 'POST') return respond(createdOrder, 201)
    if (path === `/api/orders/${createdOrder.token}`) return respond(orderView)
    if (path === `/api/orders/${createdOrder.token}/payment` && req.method === 'POST') return respond(checkoutRedirect)
    return respond({ detail: 'Not Found' }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  return {
    calls,
    requests,
    productCalls: () => calls.filter((u) => u.pathname === '/api/products'),
    paymentPosts: () => requests.filter((r) => r.url.pathname.endsWith('/payment') && r.method === 'POST'),
    orderGets: () => requests.filter((r) => r.url.pathname === `/api/orders/${createdOrder.token}`),
    orderPosts: () => requests.filter((r) => r.url.pathname === '/api/orders' && r.method === 'POST'),
  }
}
