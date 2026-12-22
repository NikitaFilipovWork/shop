import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi, type ProductPage } from '../api'
import { LoadError } from '../components/LoadError'
import { Popular } from '../components/Popular'
import { ProductGrid } from '../components/ProductCard'
import { useFavorites } from '../favorites/FavoritesContext'
import { useTitle } from '../lib/useTitle'

export function FavoritesPage() {
  useTitle('Обране')
  const { ids, keepOnly } = useFavorites()
  // Запит — за списком на момент відкриття: прибрали сердечко — картка зникає без нового завантаження.
  const [asked] = useState(ids)
  const { data, error, reload } = useApi<ProductPage>(asked.length ? `/api/products?ids=${asked.join(',')}&page_size=60` : null)
  useEffect(() => {
    // Товари, зняті з продажу, прибираємо, щоб лічильник у шапці не брехав. Додане щойно (в іншій вкладці) лишаємо.
    if (data) {
      const alive = new Set(data.items.map((p) => p.id))
      keepOnly([...alive, ...ids.filter((id) => !asked.includes(id))])
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data])
  const items = data?.items.filter((p) => ids.includes(p.id)) ?? []

  return (
    <div className="stack">
      <h1>Обране</h1>
      {error ? (
        <LoadError onRetry={reload} />
      ) : ids.length === 0 || (data && items.length === 0) ? (
        <>
          <div className="panel empty">
            <p>Тут поки порожньо. Натисніть сердечко на товарі, щоб не загубити його.</p>
            <Link to="/catalog" className="link-strong">
              До каталогу →
            </Link>
          </div>
          <Popular />
        </>
      ) : !data ? (
        <p className="muted">Завантаження…</p>
      ) : (
        <ProductGrid items={items} />
      )}
    </div>
  )
}
