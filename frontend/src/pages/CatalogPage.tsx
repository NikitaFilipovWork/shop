import { useEffect, useState, type FormEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useApi, useCategories, type Facets, type ProductPage } from '../api'
import { Crumbs } from '../components/Crumbs'
import { LoadError } from '../components/LoadError'
import { Popular } from '../components/Popular'
import { ProductGrid } from '../components/ProductCard'
import { filtersFromSearch, filtersToSearch, SORTS, toApiParams, type CatalogFilters, type Sort } from '../lib/catalogQuery'
import { parentsOf, subCategories } from '../lib/categories'
import { formatPrice, pluralUk } from '../lib/format'
import { useTitle } from '../lib/useTitle'

export function CatalogPage() {
  const { category } = useParams()
  const [params, setParams] = useSearchParams()
  const filters = filtersFromSearch(params)

  const [filtersOpen, setFiltersOpen] = useState(false)
  const activeCount = filters.colors.length + filters.brands.length + (filters.inStock ? 1 : 0) + (filters.minPrice !== null || filters.maxPrice !== null ? 1 : 0)
  const { data: categories } = useCategories()
  const { data: page, loading, error, reload } = useApi<ProductPage>(`/api/products?${toApiParams(filters, category)}`)
  const scope = new URLSearchParams({ ...(category && { category }), ...(filters.q && { q: filters.q }) }).toString()
  const { data: facets } = useApi<Facets>(`/api/products/filters${scope && `?${scope}`}`)

  // Будь-яка зміна фільтрів повертає на першу сторінку.
  const update = (patch: Partial<CatalogFilters>) => setParams(filtersToSearch({ ...filters, page: 1, ...patch }))
  const toggle = (list: string[], value: string) =>
    list.includes(value) ? list.filter((v) => v !== value) : [...list, value]

  // «Скинути» прибирає фільтри, а запит і сортування лишаються.
  const reset = () => update({ colors: [], brands: [], minPrice: null, maxPrice: null, inStock: false })
  const pageLink = (n: number) => `?${filtersToSearch({ ...filters, page: n })}`

  const current = categories?.find((c) => c.slug === category)
  const categoryName = current?.name
  const children = current && !filters.q ? subCategories(categories ?? [], current.id) : []
  const unknownCategory = Boolean(category) && categories !== null && !categoryName
  const title = filters.q
    ? `Пошук: «${filters.q}»`
    : (categoryName ?? (unknownCategory ? 'Такої категорії немає' : category ? '' : 'Усі товари'))
  useTitle(title || null)
  const total = page?.total ?? 0
  const pages = page ? Math.ceil(page.total / page.page_size) : 1
  // Старе посилання на сторінку, якої вже немає, веде на останню.
  const lastPage = page && !loading && page.items.length === 0 && pages >= 1 && filters.page > pages ? pages : null
  useEffect(() => {
    if (lastPage) setParams(filtersToSearch({ ...filters, page: lastPage }), { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lastPage])

  const chips: { label: string; remove: Partial<CatalogFilters> }[] = [
    ...(filters.inStock ? [{ label: 'Лише в наявності', remove: { inStock: false } }] : []),
    ...(filters.minPrice !== null ? [{ label: `від ${formatPrice(filters.minPrice)}`, remove: { minPrice: null } }] : []),
    ...(filters.maxPrice !== null ? [{ label: `до ${formatPrice(filters.maxPrice)}`, remove: { maxPrice: null } }] : []),
    ...filters.colors.map((c) => ({ label: c, remove: { colors: filters.colors.filter((x) => x !== c) } })),
    ...filters.brands.map((b) => ({ label: b, remove: { brands: filters.brands.filter((x) => x !== b) } })),
  ]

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

          {activeCount > 0 && (
            <button type="button" className="btn btn--ghost" onClick={reset}>
              Скинути фільтри
            </button>
          )}
        </div>
      </aside>

      <div className="stack stack--tight">
        {current && <Crumbs path={parentsOf(categories ?? [], category)} current={current.name} />}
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

        {children.length > 0 && (
          <nav aria-label="Підкатегорії" className="chips">
            {children.map((c) => (
              <Link key={c.id} to={`/catalog/${c.slug}`} className="chip">
                {c.name}
              </Link>
            ))}
          </nav>
        )}
        {chips.length > 0 && (
          <div role="group" aria-label="Обрані фільтри" className="chips">
            {chips.map((c) => (
              <button key={c.label} type="button" className="chip chip--on" aria-label={`Прибрати: ${c.label}`} onClick={() => update(c.remove)}>
                {c.label} <span aria-hidden="true">×</span>
              </button>
            ))}
          </div>
        )}

        {error ? (
          <LoadError onRetry={reload} />
        ) : loading && !page ? (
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
                {activeCount > 0 && (
                  <button type="button" className="btn btn--ghost" onClick={reset}>
                    Скинути фільтри
                  </button>
                )}
              </div>
            )}
            <Popular />
          </>
        ) : (
          <div className={loading ? 'is-loading' : undefined} aria-busy={loading}>
            <ProductGrid items={page?.items ?? []} />
          </div>
        )}

        {pages > 1 && (
          <nav className="pager" aria-label="Сторінки">
            {filters.page > 1 && (
              <Link to={pageLink(filters.page - 1)} className="btn btn--ghost" rel="prev">
                ← Назад
              </Link>
            )}
            {pageNumbers(filters.page, pages).map((n, i) =>
              n === null ? (
                <span key={`gap${i}`}>…</span>
              ) : (
                <Link
                  key={n}
                  to={pageLink(n)}
                  className="pager__num"
                  aria-label={`Сторінка ${n}`}
                  aria-current={n === filters.page ? 'page' : undefined}
                >
                  {n}
                </Link>
              ),
            )}
            {filters.page < pages && (
              <Link to={pageLink(filters.page + 1)} className="btn btn--ghost" rel="next">
                Далі →
              </Link>
            )}
          </nav>
        )}
      </div>
    </div>
  )
}

/** Номери сторінок: перша, остання й сусіди поточної; null — пропуск «…». */
function pageNumbers(current: number, pages: number): (number | null)[] {
  const shown = Array.from({ length: pages }, (_, i) => i + 1).filter(
    (n) => n === 1 || n === pages || Math.abs(n - current) <= 1,
  )
  return shown.flatMap((n, i) => (i > 0 && n - shown[i - 1] > 1 ? [null, n] : [n]))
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
