import { Link } from 'react-router-dom'
import type { ProductListItem } from '../api'
import { discountPercent } from '../lib/format'
import { CartIcon, ProductGlyph } from './icons'
import { Price } from './Price'
import { StockLabel } from './StockLabel'

export function ProductCard({ p }: { p: ProductListItem }) {
  const discount = discountPercent(p.price, p.old_price)
  const url = `/product/${p.slug}`
  return (
    <article className="card">
      <Link to={url} className={`card__media tint-${p.category_slug ?? 'other'}`} tabIndex={-1} aria-hidden="true">
        {p.image ? <img src={p.image} alt="" loading="lazy" /> : <ProductGlyph category={p.category_slug} />}
        {discount !== null && <span className="badge badge--sale">−{discount}%</span>}
      </Link>
      <div className="card__body">
        <Price price={p.price} oldPrice={p.old_price} />
        <Link to={url} className="card__name">
          {p.name}
        </Link>
        {p.colors.length > 1 && (
          <div className="card__colors" aria-label={`Кольори: ${p.colors.map((c) => c.name).join(', ')}`}>
            {p.colors.slice(0, 5).map((c) => (
              <span key={c.name} className="swatch swatch--small" style={{ background: c.hex ?? '#ccc' }} />
            ))}
          </div>
        )}
        <div className="card__foot">
          <StockLabel stock={p.stock} />
          {p.in_stock && (
            <Link to={url} className="btn-buy btn-buy--icon" aria-label={`Обрати: ${p.name}`}>
              <CartIcon size={20} />
            </Link>
          )}
        </div>
      </div>
    </article>
  )
}

export function ProductGrid({ items }: { items: ProductListItem[] }) {
  return (
    <div className="grid">
      {items.map((p) => (
        <ProductCard key={p.id} p={p} />
      ))}
    </div>
  )
}
