import { Link } from 'react-router-dom'
import type { ProductListItem } from '../api'
import { useCart } from '../cart/CartContext'
import { discountPercent } from '../lib/format'
import { FavoriteButton } from './FavoriteButton'
import { CartIcon, CheckIcon, ProductGlyph } from './icons'
import { Price } from './Price'
import { StockLabel } from './StockLabel'

/** Кнопка в картці: один варіант — купити одразу (як у Rozetka), кілька кольорів — обрати на сторінці товару.
 *  wide — з підписом, на всю ширину. */
export function CardBuy({ p, url, wide }: { p: ProductListItem; url: string; wide?: boolean }) {
  const { items, dispatch } = useCart()
  if (!p.in_stock) return null
  const look = `btn-buy ${wide ? 'btn-buy--wide' : 'btn-buy--icon'}`
  if (p.variant_id === null || p.variant_id === undefined) {
    return (
      <Link to={url} className={look} aria-label={`Обрати: ${p.name}`}>
        <CartIcon size={20} />
        {wide && 'Обрати'}
      </Link>
    )
  }
  const variantId = p.variant_id
  if (items.some((i) => i.variantId === variantId)) {
    return (
      <Link to="/cart" className={`${look} btn-buy--done`} aria-label={`В кошику: ${p.name}`}>
        <CheckIcon size={20} />
        {wide && 'У кошику'}
      </Link>
    )
  }
  return (
    <button
      type="button"
      className={look}
      aria-label={`Купити: ${p.name}`}
      onClick={() =>
        dispatch({
          type: 'add',
          item: {
            variantId,
            productSlug: p.slug,
            name: p.name,
            variantLabel: '',
            price: p.price,
            image: p.image,
            stock: p.stock,
            qty: 1,
          },
        })
      }
    >
      <CartIcon size={20} />
      {wide && 'Купити'}
    </button>
  )
}

export function ProductCard({ p }: { p: ProductListItem }) {
  const discount = discountPercent(p.price, p.old_price)
  const url = `/product/${p.slug}`
  return (
    <article className={`card${p.in_stock ? '' : ' card--out'}`}>
      <Link to={url} className={`card__media tint-${p.category_slug ?? 'other'}`} tabIndex={-1} aria-hidden="true">
        {p.image ? <img src={p.image} alt="" loading="lazy" /> : <ProductGlyph category={p.category_slug} />}
        {discount !== null && <span className="badge badge--sale">−{discount}%</span>}
      </Link>
      <FavoriteButton id={p.id} name={p.name} className="fav--card" />
      <div className="card__body">
        <Price price={p.price} oldPrice={p.old_price} from={p.price_from} />
        <Link to={url} className="card__name">
          {p.name}
        </Link>
        {p.colors.length > 1 && (
          <div className="card__colors" role="img" aria-label={`Кольори: ${p.colors.map((c) => c.name).join(', ')}`}>
            {p.colors.slice(0, 5).map((c) => (
              <span key={c.name} className="swatch swatch--small" style={{ background: c.hex ?? '#ccc' }} />
            ))}
            {p.colors.length > 5 && <span className="muted small">+{p.colors.length - 5}</span>}
          </div>
        )}
        <div className="card__foot">
          <StockLabel stock={p.stock} />
          <CardBuy p={p} url={url} />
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
