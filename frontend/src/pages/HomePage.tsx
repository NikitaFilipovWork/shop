import { Link } from 'react-router-dom'
import { useApi, type ProductPage, type Showcase } from '../api'
import { LoadError } from '../components/LoadError'
import { ProductGrid } from '../components/ProductCard'
import { RecentlyViewed } from '../components/RecentlyViewed'
import { filled, SHOP } from '../config'
import { CategoryTiles } from '../home/CategoryTiles'
import { Kit, KitSkeleton } from '../home/Kit'
import { kitSlots } from '../home/kit'
import { ShopBlock } from '../home/ShopBlock'
import { useTitle } from '../lib/useTitle'

/** Набору немає з чого скласти (або сервер не відповів): простий заголовок і шлях у каталог. */
function PlainHero() {
  return (
    <section className="plain-hero">
      <h1 className="script">Усе до школи: рюкзаки, пенали, пляшки й термоси</h1>
      <p>{filled(' ', 'Відправляємо Новою Поштою', SHOP.shipping)}. Самовивіз безкоштовний.</p>
      <Link to="/catalog" className="btn btn--ink">
        До каталогу
      </Link>
    </section>
  )
}

export function HomePage() {
  useTitle(null)
  const showcase = useApi<Showcase>('/api/showcase')
  const slots = showcase.data ? kitSlots(showcase.data) : []
  const featured = useApi<ProductPage>('/api/products?featured=true&page_size=8')
  // Поки менеджер не відмітив «На головній», показуємо те, що є в наявності (найпопулярніше).
  const noFeatured = featured.data !== null && featured.data.items.length === 0
  const fallback = useApi<ProductPage>(noFeatured ? '/api/products?in_stock=true&page_size=8' : null)
  const { data, loading, error, reload } = noFeatured ? fallback : featured

  return (
    <div className="home">
      {slots.length > 0 ? <Kit slots={slots} /> : showcase.loading ? <KitSkeleton /> : <PlainHero />}

      {/* Нижче — лише коли верх готовий: інакше блоки з'являлись би і стрибали. */}
      {!showcase.loading && (
        <>
          <CategoryTiles categories={showcase.data?.categories ?? []} />

          <section className="stack stack--tight">
            <div className="section-head">
              <h2>Популярні товари</h2>
              <Link to="/catalog" className="link-strong">
                Усі товари
              </Link>
            </div>
            {error ? (
              <LoadError onRetry={reload} />
            ) : loading && !data ? (
              <p className="muted">Завантаження…</p>
            ) : (
              <ProductGrid items={data?.items ?? []} />
            )}
          </section>

          <RecentlyViewed />
          <ShopBlock />
        </>
      )}
    </div>
  )
}
