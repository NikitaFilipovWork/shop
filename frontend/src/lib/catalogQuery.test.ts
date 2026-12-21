import { describe, expect, it } from 'vitest'
import { filtersFromSearch, filtersToSearch, toApiParams } from './catalogQuery'

describe('фільтри каталогу в адресі сторінки', () => {
  it('порожня адреса → значення за замовчуванням', () => {
    expect(filtersFromSearch(new URLSearchParams(''))).toEqual({
      q: '',
      colors: [],
      brands: [],
      minPrice: null,
      maxPrice: null,
      inStock: false,
      sort: 'popular',
      page: 1,
    })
  })

  it('читає всі фільтри', () => {
    const f = filtersFromSearch(
      new URLSearchParams('q=термос&color=Синій&color=Рожевий&brand=Kite&min=300&max=900&stock=1&sort=price_asc&page=2'),
    )
    expect(f).toEqual({
      q: 'термос',
      colors: ['Синій', 'Рожевий'],
      brands: ['Kite'],
      minPrice: 300,
      maxPrice: 900,
      inStock: true,
      sort: 'price_asc',
      page: 2,
    })
  })

  it('ігнорує сміття в адресі', () => {
    const f = filtersFromSearch(new URLSearchParams('sort=random&page=-3&min=abc'))
    expect(f.sort).toBe('popular')
    expect(f.page).toBe(1)
    expect(f.minPrice).toBeNull()
  })

  it('записує в адресу лише те, що відрізняється від замовчування', () => {
    const s = filtersToSearch({ ...filtersFromSearch(new URLSearchParams()), colors: ['Синій'], inStock: true })
    expect(s.toString()).toBe(new URLSearchParams([['color', 'Синій'], ['stock', '1']]).toString())
  })

  it('туди й назад дає те саме', () => {
    const qs = 'q=рюкзак&color=Чорний&brand=GoPack&min=100&max=2000&stock=1&sort=new&page=3'
    expect(filtersFromSearch(filtersToSearch(filtersFromSearch(new URLSearchParams(qs))))).toEqual(
      filtersFromSearch(new URLSearchParams(qs)),
    )
  })
})

describe('параметри для API', () => {
  it('перекладає фільтри в запит до /api/products', () => {
    const p = toApiParams(
      { q: 'термос', colors: ['Синій'], brands: [], minPrice: 300, maxPrice: null, inStock: true, sort: 'new', page: 2 },
      'termosy',
    )
    expect(p.toString()).toBe(
      new URLSearchParams([
        ['category', 'termosy'],
        ['q', 'термос'],
        ['color', 'Синій'],
        ['min_price', '300'],
        ['in_stock', 'true'],
        ['sort', 'new'],
        ['page', '2'],
      ]).toString(),
    )
  })
})
