/** Звернення до бекенду (FastAPI). Типи повторюють схеми з backend/app/schemas/catalog.py. */
import { useCallback, useEffect, useState } from 'react'

export type Category = { id: number; name: string; slug: string; parent_id: number | null }
export type Color = { name: string; hex: string | null }

export type ProductListItem = {
  id: number
  slug: string
  name: string
  brand: string | null
  category_slug: string | null
  price: number
  /** Ціни кольорів різні: показуємо «від …». */
  price_from?: boolean
  old_price: number | null
  in_stock: boolean
  stock: number
  colors: Color[]
  image: string | null
  is_featured: boolean
  /** Є, якщо у товару один варіант: тоді купити можна прямо з картки. */
  variant_id?: number | null
}

export type ProductPage = { items: ProductListItem[]; total: number; page: number; page_size: number }
/** Варіант, який кладемо в кошик одним натиском: найдешевший з наявних. */
export type Offer = {
  variant_id: number
  label: string
  price: number
  old_price: number | null
  stock: number
  /** Мініатюра 480 px і велике фото. */
  image: string
  photo: string
}
export type ShowcaseItem = ProductListItem & { offer: Offer }
export type Showcase = { categories: { name: string; slug: string; count: number; items: ShowcaseItem[] }[] }
export type Facets = { brands: string[]; colors: Color[]; min_price: number | null; max_price: number | null }

export type Variant = {
  id: number
  sku: string | null
  color: string | null
  color_hex: string | null
  size: string | null
  price: number
  old_price: number | null
  stock: number
  in_stock: boolean
}

export type ProductDetail = {
  id: number
  slug: string
  name: string
  description: string
  brand: string | null
  category: { name: string; slug: string } | null
  variants: Variant[]
  images: { url: string; thumb?: string | null; variant_id: number | null }[]
  /** Магазин може надсилати листи «знову в наявності». */
  notify_available?: boolean
  specs: { name: string; value: string }[]
  video_url: string | null
  /** Кадри 360° по колу; порожньо — не знімали. */
  spin?: string[]
  /** 3D-модель GLB. */
  model?: string | null
}

export class ApiError extends Error {
  status: number
  body: unknown
  constructor(status: number, body?: unknown) {
    super(`API ${status}`)
    this.status = status
    this.body = body
  }
}

export async function postJson<T>(path: string, data: unknown): Promise<T> {
  const r = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  const body: unknown = await r.json().catch(() => null)
  if (!r.ok) throw new ApiError(r.status, body)
  return body as T
}

// ---------- Замовлення й Нова Пошта ----------

export type NpCity = { ref: string; name: string; area: string }
export type NpWarehouse = { ref: string; name: string; number: string; kind: 'branch' | 'postomat' | 'other' }

/** online — карткою на сайті, cod — при отриманні. */
export type PaymentMethod = 'online' | 'cod'

export type OrderRequest = {
  customer: { name: string; phone: string; email: string | null }
  delivery:
    | { method: 'pickup' }
    | {
        method: 'nova_poshta'
        /** null — довідник Нової Пошти не відповідав, адресу вписано вручну. */
        city_ref: string | null
        city_name: string
        warehouse_ref: string | null
        warehouse_name: string
      }
  payment_method: PaymentMethod
  comment: string
  items: { variant_id: number; qty: number }[]
}
export type OrderCreated = { number: string; token: string; status: string; total: number }
export type StockProblem = { variant_id: number; requested: number; available: number }
export type OrderView = {
  number: string
  status: string
  payment_method?: PaymentMethod
  /** Остання спроба оплати: null — ще не платили, created — рахунок створено, success/sandbox, failure/error/expired… */
  payment_status: string | null
  total: number
  items: { variant_id?: number | null; product_name: string; variant_label: string; price: number; qty: number }[]
  delivery: { method: string; city_name: string | null; warehouse_name: string | null }
  /** Номер накладної Нової Пошти — з'являється, коли менеджер відправив замовлення. */
  ttn?: string | null
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(path, { signal })
  if (!r.ok) throw new ApiError(r.status)
  return (await r.json()) as T
}

type State<T> = { data: T | null; error: ApiError | Error | null; loading: boolean }

/** Завантажити дані з API; при зміні адреси запит повторюється, старий скасовується. reload — спробувати ще раз. */
export function useApi<T>(path: string | null): State<T> & { reload: () => void } {
  const [state, setState] = useState<State<T>>({ data: null, error: null, loading: path !== null })
  const [attempt, setAttempt] = useState(0)
  const reload = useCallback(() => setAttempt((n) => n + 1), [])

  useEffect(() => {
    if (path === null) return
    const ctrl = new AbortController()
    setState((s) => ({ ...s, loading: true, error: null }))
    getJson<T>(path, ctrl.signal)
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((error: Error) => {
        if (error.name !== 'AbortError') setState({ data: null, error, loading: false })
      })
    return () => ctrl.abort()
  }, [path, attempt])

  return { ...state, reload }
}

export const useCategories = () => useApi<Category[]>('/api/categories')
