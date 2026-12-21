import { Link } from 'react-router-dom'
import { useApi, useCategories, type ProductPage } from '../api'
import { ProductGrid } from '../components/ProductCard'
import { Benefits } from '../components/Benefits'

export function HomePage() {
  const { data, loading } = useApi<ProductPage>('/api/products?featured=true&page_size=8')
  const { data: categories } = useCategories()

  return (
    <div className="with-aside">
      <aside className="aside">
        <nav className="panel" aria-label="Каталог">
          <h2 className="panel__title">Каталог</h2>
          <ul className="cat-list">
            {(categories ?? []).map((c) => (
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
            <p>Відправляємо Новою Поштою в день замовлення. Самовивіз — безкоштовно.</p>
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
          {loading && !data ? <p className="muted">Завантаження…</p> : <ProductGrid items={data?.items ?? []} />}
        </section>
      </div>
    </div>
  )
}
