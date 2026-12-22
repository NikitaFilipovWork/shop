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
/** Фото обраного кольору, далі спільні; чужі кольори — лише якщо інших фото немає. */
function variantImages(product: ProductDetail, variantId: number) {
  const own = product.images.filter((i) => i.variant_id === variantId)
  const images = [...own, ...product.images.filter((i) => i.variant_id === null)]
  return images.length > 0 ? images : product.images
}
/** Вбудовуємо лише YouTube: інше посилання (помилка в адмінці) просто не показуємо. */
const youtubeId = (url: string | null) =>
  url?.match(/^https:\/\/(?:www\.)?(?:youtube\.com\/watch\?v=|youtu\.be\/)([\w-]{11})/)?.[1] ?? null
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
  const [photo, setPhoto] = useState(0)
  const variant = product.variants.find((v) => v.id === selectedId) ?? firstAvailable
  const name = variantNames(product.variants)
  const images = variantImages(product, variant.id)
  const image = images[photo] ?? images[0]
  const video = youtubeId(product.video_url)
  const specs = [...product.specs, ...(variant.sku ? [{ name: 'Артикул', value: variant.sku }] : [])]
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
        image: images[0]?.url ?? null,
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
        <div className="gallery">
          <div className={`product__media ${image ? 'product__media--photo' : `tint-${product.category?.slug ?? 'other'}`}`}>
            {image ? <img src={image.url} alt={product.name} /> : <ProductGlyph category={product.category?.slug ?? null} size={180} />}
            {discount !== null && <span className="badge badge--sale">−{discount}%</span>}
          </div>
          {images.length > 1 && (
            <div className="gallery__thumbs">
              {images.map((i, n) => (
                <button
                  key={i.url}
                  type="button"
                  className="gallery__thumb"
                  aria-label={`Фото ${n + 1} з ${images.length}`}
                  aria-pressed={i === image}
                  onClick={() => setPhoto(n)}
                >
                  <img src={i.url} alt="" loading="lazy" />
                </button>
              ))}
            </div>
          )}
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
                        setPhoto(0)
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

      {(specs.length > 0 || video) && (
        <div className={`details${specs.length > 0 && video ? ' details--two' : ''}`}>
          {specs.length > 0 && (
            <section className="panel">
              <h2>Характеристики</h2>
              <table className="specs">
                <tbody>
                  {specs.map((s) => (
                    <tr key={s.name}>
                      <th scope="row">{s.name}</th>
                      <td>{s.value}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
          {video && (
            <section className="panel">
              <h2>Відео</h2>
              <iframe
                className="video"
                src={`https://www.youtube-nocookie.com/embed/${video}`}
                title={`Відео: ${product.name}`}
                loading="lazy"
                allow="encrypted-media; picture-in-picture; fullscreen"
                referrerPolicy="strict-origin-when-cross-origin"
              />
              <p>
                <a href={`https://www.youtube.com/watch?v=${video}`} target="_blank" rel="noreferrer">
                  Дивитися на YouTube
                </a>
              </p>
            </section>
          )}
        </div>
      )}
      <Benefits />
    </div>
  )
}
