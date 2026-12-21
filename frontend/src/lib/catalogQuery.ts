/** Фільтри каталогу живуть в адресі сторінки: посиланням на добірку можна поділитися,
 *  а кнопка «Назад» у браузері повертає попередні фільтри. */

export const SORTS = {
  popular: 'Популярні',
  price_asc: 'Спочатку дешевші',
  price_desc: 'Спочатку дорожчі',
  new: 'Новинки',
} as const
export type Sort = keyof typeof SORTS

export type CatalogFilters = {
  q: string
  colors: string[]
  brands: string[]
  minPrice: number | null
  maxPrice: number | null
  inStock: boolean
  sort: Sort
  page: number
}

const num = (v: string | null): number | null => {
  if (v === null || v.trim() === '') return null
  const n = Number(v)
  return Number.isFinite(n) && n >= 0 ? n : null
}

export function filtersFromSearch(s: URLSearchParams): CatalogFilters {
  const sort = s.get('sort')
  const page = Math.floor(Number(s.get('page')))
  return {
    q: s.get('q') ?? '',
    colors: s.getAll('color'),
    brands: s.getAll('brand'),
    minPrice: num(s.get('min')),
    maxPrice: num(s.get('max')),
    inStock: s.get('stock') === '1',
    sort: sort && sort in SORTS ? (sort as Sort) : 'popular',
    page: Number.isFinite(page) && page >= 1 ? page : 1,
  }
}

export function filtersToSearch(f: CatalogFilters): URLSearchParams {
  const s = new URLSearchParams()
  if (f.q) s.set('q', f.q)
  f.colors.forEach((c) => s.append('color', c))
  f.brands.forEach((b) => s.append('brand', b))
  if (f.minPrice !== null) s.set('min', String(f.minPrice))
  if (f.maxPrice !== null) s.set('max', String(f.maxPrice))
  if (f.inStock) s.set('stock', '1')
  if (f.sort !== 'popular') s.set('sort', f.sort)
  if (f.page > 1) s.set('page', String(f.page))
  return s
}

export function toApiParams(f: CatalogFilters, category?: string): URLSearchParams {
  const p = new URLSearchParams()
  if (category) p.set('category', category)
  if (f.q) p.set('q', f.q)
  f.colors.forEach((c) => p.append('color', c))
  f.brands.forEach((b) => p.append('brand', b))
  if (f.minPrice !== null) p.set('min_price', String(f.minPrice))
  if (f.maxPrice !== null) p.set('max_price', String(f.maxPrice))
  if (f.inStock) p.set('in_stock', 'true')
  p.set('sort', f.sort)
  if (f.page > 1) p.set('page', String(f.page))
  return p
}
