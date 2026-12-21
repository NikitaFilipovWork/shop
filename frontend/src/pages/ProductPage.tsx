import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, useApi, type ProductDetail, type Variant } from '../api'
import { useCart } from '../cart/CartContext'
import { Benefits } from '../components/Benefits'
import { ProductGlyph } from '../components/icons'
import { Price } from '../components/Price'
import { StockLabel } from '../components/StockLabel'
import { discountPercent } from '../lib/format'

/** Підпис варіанта: лише те, чим варіанти відрізняються (колір, розмір). */
function variantNames(variants: Variant[]) {
  const sizes = new Set(variants.map((v) => v.size))
  const showSize = sizes.size > 1
  return (v: Variant) => [v.color, showSize ? v.size : null].filter(Boolean).join(' / ') || v.sku || `Варіант ${v.id}`
}
const fullLabel = (v: Variant) => [v.color, v.size].filter(Boolean).join(' / ')

export function ProductPage() {
  const { slug } = useParams()
  const { data: product, error, loading } = useApi<ProductDetail>(`/api/products/${encodeURIComponent(slug ?? '')}`)

  if (error) {
    return (
      <div className="panel empty">
        <h1>{error instanceof ApiError && error.status === 404 ? 'Товар не знайдено' : 'Не вдалося завантажити товар'}</h1>
        <Link to="/catalog" className="link-strong">
          До каталогу →
        </Link>
      </div>
    )
  }
  if (loading || !product) return <p className="muted">Завантаження…</p>
  return <ProductView key={product.id} product={product} />
}

function ProductView({ product }: { product: ProductDetail }) {
  const { dispatch } = useCart()
  const firstAvailable = product.variants.find((v) => v.in_stock) ?? product.variants[0]
  const [selectedId, setSelectedId] = useState(firstAvailable.id)
  const [added, setAdded] = useState(false)
  const variant = product.variants.find((v) => v.id === selectedId) ?? firstAvailable
  const name = variantNames(product.variants)
  const image = product.images.find((i) => i.variant_id === variant.id) ?? product.images[0]
  const discount = discountPercent(variant.price, variant.old_price)

  const buy = () => {
    dispatch({
      type: 'add',
      item: {
        variantId: variant.id,
        productSlug: product.slug,
        name: product.name,
        variantLabel: fullLabel(variant),
        price: variant.price,
        image: image?.url ?? null,
        stock: variant.stock,
        qty: 1,
      },
    })
    setAdded(true)
  }

  return (
    <div className="stack">
      <nav aria-label="Навігаційний ланцюжок" className="crumbs">
        <Link to="/">Головна</Link>
        {product.category && (
          <>
            {' / '}
            <Link to={`/catalog/${product.category.slug}`}>{product.category.name}</Link>
          </>
        )}
      </nav>

      <div className="product">
        <div className={`product__media tint-${product.category?.slug ?? 'other'}`}>
          {image ? <img src={image.url} alt={product.name} /> : <ProductGlyph category={product.category?.slug ?? null} size={180} />}
          {discount !== null && <span className="badge badge--sale">−{discount}%</span>}
        </div>

        <div className="product__info panel">
          {product.brand && <p className="muted">{product.brand}</p>}
          <h1>{product.name}</h1>
          <Price price={variant.price} oldPrice={variant.old_price} large />

          {product.variants.length > 1 && (
            <fieldset className="variants">
              <legend>Варіант: {name(variant)}</legend>
              <div className="variants__list">
                {product.variants.map((v) => (
                  <label key={v.id} className={`variant${v.in_stock ? '' : ' variant--out'}`}>
                    <input
                      type="radio"
                      name="variant"
                      value={v.id}
                      checked={v.id === variant.id}
                      onChange={() => {
                        setSelectedId(v.id)
                        setAdded(false)
                      }}
                    />
                    {v.color_hex && <span className="swatch" style={{ background: v.color_hex }} aria-hidden="true" />}
                    {name(v)}
                  </label>
                ))}
              </div>
            </fieldset>
          )}

          <StockLabel stock={variant.stock} />

          {variant.in_stock ? (
            <button type="button" className="btn btn-buy" onClick={buy}>
              Купити
            </button>
          ) : (
            <p className="muted">Цього варіанта зараз немає. Оберіть інший колір або зазирніть пізніше.</p>
          )}
          {added && (
            <p role="status" className="added">
              Додано в кошик. <Link to="/cart" className="link-strong">Перейти до кошика →</Link>
            </p>
          )}

          {product.description && (
            <section>
              <h2>Опис</h2>
              <p className="description">{product.description}</p>
            </section>
          )}
        </div>
      </div>
      <Benefits />
    </div>
  )
}
