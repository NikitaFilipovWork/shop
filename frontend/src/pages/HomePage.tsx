import { Link } from 'react-router-dom'
import { useApi, useCategories, type ProductPage } from '../api'
import { ProductGrid } from '../components/ProductCard'
import { RecentlyViewed } from '../components/RecentlyViewed'
import { Benefits } from '../components/Benefits'
import { LoadError } from '../components/LoadError'
import { topCategories } from '../lib/categories'
import { filled, SHOP } from '../config'
import { useTitle } from '../lib/useTitle'

export function HomePage() {
  useTitle(null)
  const featured = useApi<ProductPage>('/api/products?featured=true&page_size=8')
  // Поки менеджер не відмітив «На головній», показуємо те, що є в наявності (найпопулярніше).
  const noFeatured = featured.data !== null && featured.data.items.length === 0
  const fallback = useApi<ProductPage>(noFeatured ? '/api/products?in_stock=true&page_size=8' : null)
  const { data, loading, error, reload } = noFeatured ? fallback : featured
  const { data: categories } = useCategories()

  return (
    <div className="with-aside">
      <aside className="aside">
        <nav className="panel" aria-label="Каталог">
          <h2 className="panel__title">Каталог</h2>
          <ul className="cat-list">
            {topCategories(categories ?? []).map((c) => (
              <li key={c.id}>
                <Link to={`/catalog/${c.slug}`}>{c.name}</Link>
              </li>
            ))}
          </ul>
        </nav>
        <Benefits />
      </aside>

      <div className="stack">
        <section className="hero">
          <div className="hero__text">
            <h1>Усе до школи: рюкзаки, пенали, пляшки й термоси</h1>
            <p>{filled(' ', 'Відправляємо Новою Поштою', SHOP.shipping)}. Самовивіз — безкоштовно.</p>
          </div>
          <Link to="/catalog" className="btn btn--light">
            До каталогу →
          </Link>
        </section>

        <section className="stack stack--tight">
          <div className="section-head">
            <h2>Популярні товари</h2>
            <Link to="/catalog" className="link-strong">
              Усі товари →
            </Link>
          </div>
          {error ? (
            <LoadError onRetry={reload} />
          ) : loading && !data ? <p className="muted">Завантаження…</p> : <ProductGrid items={data?.items ?? []} />}
        </section>

        <RecentlyViewed />
      </div>
    </div>
  )
}
