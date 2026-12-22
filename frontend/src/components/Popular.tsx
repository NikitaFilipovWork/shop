import { useApi, type ProductPage } from '../api'
import { ProductGrid } from './ProductCard'

/** Популярні товари в наявності — щоб порожній пошук чи кошик не закінчувався глухим кутом. */
export function Popular({ limit = 4 }: { limit?: number }) {
  const { data } = useApi<ProductPage>(`/api/products?in_stock=true&page_size=${limit}`)
  if (!data || data.items.length === 0) return null
  return (
    <section className="stack stack--tight" aria-labelledby="popular-title">
      <h2 id="popular-title">Популярні товари</h2>
      <ProductGrid items={data.items.slice(0, limit)} />
    </section>
  )
}
