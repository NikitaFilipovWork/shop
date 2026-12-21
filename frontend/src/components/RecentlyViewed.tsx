import { useState } from 'react'
import { useApi, type ProductPage } from '../api'
import { loadViewed } from '../lib/viewed'
import { ProductGrid } from './ProductCard'

/** Блок «Ви переглядали» з актуальними цінами й наявністю (дані — з сервера, не з пам'яті браузера). */
export function RecentlyViewed({ exclude, limit = 4 }: { exclude?: number; limit?: number }) {
  // Список беремо один раз при показі сторінки: щоб поточний товар не «стрибав» у блок.
  const [ids] = useState(() => loadViewed().filter((id) => id !== exclude).slice(0, limit))
  const { data } = useApi<ProductPage>(ids.length ? `/api/products?ids=${ids.join(',')}` : null)
  if (!data || data.items.length === 0) return null
  return (
    <section className="stack stack--tight" aria-labelledby="viewed-title">
      <h2 id="viewed-title">Ви переглядали</h2>
      <ProductGrid items={data.items} />
    </section>
  )
}
