import { useState, type FormEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useApi, useCategories, type Facets, type ProductPage } from '../api'
import { Popular } from '../components/Popular'
import { ProductGrid } from '../components/ProductCard'
import { filtersFromSearch, filtersToSearch, SORTS, toApiParams, type CatalogFilters, type Sort } from '../lib/catalogQuery'
import { pluralUk } from '../lib/format'
import { useTitle } from '../lib/useTitle'

export function CatalogPage() {
  const { category } = useParams()
  const [params, setParams] = useSearchParams()
  const filters = filtersFromSearch(params)

  const [filtersOpen, setFiltersOpen] = useState(false)
  const activeCount = filters.colors.length + filters.brands.length + (filters.inStock ? 1 : 0) + (filters.minPrice !== null || filters.maxPrice !== null ? 1 : 0)
  const { data: categories } = useCategories()
  const { data: page, loading } = useApi<ProductPage>(`/api/products?${toApiParams(filters, category)}`)
  const { data: facets } = useApi<Facets>(
    `/api/products/filters${category ? `?${new URLSearchParams({ category })}` : ''}`,
  )

  // Будь-яка зміна фільтрів повертає на першу сторінку.
  const update = (patch: Partial<CatalogFilters>) => setParams(filtersToSearch({ ...filters, page: 1, ...patch }))
  const toggle = (list: string[], value: string) =>
    list.includes(value) ? list.filter((v) => v !== value) : [...list, value]

  const categoryName = categories?.find((c) => c.slug === category)?.name
  const unknownCategory = Boolean(category) && categories !== null && !categoryName
  const title = filters.q
    ? `Пошук: «${filters.q}»`
    : (categoryName ?? (unknownCategory ? 'Такої категорії немає' : category ? '' : 'Усі товари'))
  useTitle(title || null)
  const total = page?.total ?? 0
  const pages = page ? Math.ceil(page.total / page.page_size) : 1

  return (
    <div className="with-aside">
      <aside className="aside">
        <button
          type="button"
          className="btn btn--ghost filters-toggle"
          aria-expanded={filtersOpen}
          aria-controls="filters"
          onClick={() => setFiltersOpen((o) => !o)}
        >
          {filtersOpen ? 'Сховати фільтри' : `Фільтри${activeCount ? ` · ${activeCount}` : ''}`}
        </button>
        <div id="filters" className={`panel filters${filtersOpen ? ' filters--open' : ''}`}>
          <h2 className="panel__title">Фільтри</h2>

          <label className="check">
            <input type="checkbox" checked={filters.inStock} onChange={(e) => update({ inStock: e.target.checked })} />
            Лише в наявності
          </label>

          <PriceFilter key={`${filters.minPrice}-${filters.maxPrice}`} filters={filters} facets={facets} onApply={update} />

          {facets && facets.colors.length > 0 && (
            <fieldset className="filters__group">
              <legend>Колір</legend>
              {facets.colors.map((c) => (
                <label key={c.name} className="check">
                  <input
                    type="checkbox"
                    checked={filters.colors.includes(c.name)}
                    onChange={() => update({ colors: toggle(filters.colors, c.name) })}
                  />
                  <span className="swatch swatch--small" style={{ background: c.hex ?? '#ccc' }} aria-hidden="true" />
                  {c.name}
                </label>
              ))}
            </fieldset>
          )}

          {facets && facets.brands.length > 0 && (
            <fieldset className="filters__group">
              <legend>Бренд</legend>
              {facets.brands.map((b) => (
                <label key={b} className="check">
                  <input
                    type="checkbox"
                    checked={filters.brands.includes(b)}
                    onChange={() => update({ brands: toggle(filters.brands, b) })}
                  />
                  {b}
                </label>
              ))}
            </fieldset>
          )}

          {params.toString() !== '' && (
            <button type="button" className="btn btn--ghost" onClick={() => setParams(new URLSearchParams())}>
              Скинути фільтри
            </button>
          )}
        </div>
      </aside>

      <div className="stack stack--tight">
        <div className="section-head">
          <div>
            <h1>{title}</h1>
            {page && !unknownCategory && <p className="muted">{`${total} ${pluralUk(total, ['товар', 'товари', 'товарів'])}`}</p>}
          </div>
          <label className="sort">
            <span className="visually-hidden">Сортування</span>
            <select
              aria-label="Сортування"
              value={filters.sort}
              onChange={(e) => update({ sort: e.target.value as Sort })}
            >
              {Object.entries(SORTS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {loading && !page ? (
          <p className="muted">Завантаження…</p>
        ) : total === 0 ? (
          <>
            {unknownCategory ? (
              <div className="panel empty">
                <p className="muted">Можливо, посилання застаріло або товари цієї категорії закінчилися.</p>
                <Link to="/catalog" className="link-strong">
                  Усі товари →
                </Link>
              </div>
            ) : (
              <div className="panel empty">
                <h2>Нічого не знайдено</h2>
                <p className="muted">Спробуйте змінити запит або прибрати частину фільтрів.</p>
              </div>
            )}
            <Popular />
          </>
        ) : (
          <ProductGrid items={page?.items ?? []} />
        )}

        {pages > 1 && (
          <nav className="pager" aria-label="Сторінки">
            <button type="button" className="btn btn--ghost" disabled={filters.page <= 1} onClick={() => setParams(filtersToSearch({ ...filters, page: filters.page - 1 }))}>
              ← Назад
            </button>
            <span>
              Сторінка {filters.page} з {pages}
            </span>
            <button type="button" className="btn btn--ghost" disabled={filters.page >= pages} onClick={() => setParams(filtersToSearch({ ...filters, page: filters.page + 1 }))}>
              Далі →
            </button>
          </nav>
        )}
      </div>
    </div>
  )
}

function PriceFilter({
  filters,
  facets,
  onApply,
}: {
  filters: CatalogFilters
  facets: Facets | null
  onApply: (p: Partial<CatalogFilters>) => void
}) {
  const [min, setMin] = useState(filters.minPrice?.toString() ?? '')
  const [max, setMax] = useState(filters.maxPrice?.toString() ?? '')
  const toNum = (v: string) => (v.trim() === '' || Number.isNaN(Number(v)) ? null : Number(v))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onApply({ minPrice: toNum(min), maxPrice: toNum(max) })
  }

  return (
    <form className="filters__group" onSubmit={submit}>
      <fieldset>
        <legend>Ціна, ₴</legend>
        <div className="price-range">
          <input inputMode="numeric" aria-label="Ціна від" placeholder={facets?.min_price?.toString() ?? 'від'} value={min} onChange={(e) => setMin(e.target.value)} />
          <span aria-hidden="true">—</span>
          <input inputMode="numeric" aria-label="Ціна до" placeholder={facets?.max_price?.toString() ?? 'до'} value={max} onChange={(e) => setMax(e.target.value)} />
        </div>
        <button type="submit" className="btn btn--ghost btn--small">
          Застосувати
        </button>
      </fieldset>
    </form>
  )
}
