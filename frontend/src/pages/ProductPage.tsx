import { useEffect, useId, useRef, useState, type RefObject } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { RecentlyViewed } from '../components/RecentlyViewed'
import { rememberViewed } from '../lib/viewed'
import { ApiError, useApi, useCategories, type ProductDetail, type ProductListItem, type Variant } from '../api'
import { useCart } from '../cart/CartContext'
import { Benefits } from '../components/Benefits'
import { Crumbs } from '../components/Crumbs'
import { FavoriteButton } from '../components/FavoriteButton'
import { QtyInput } from '../components/QtyInput'
import { parentsOf } from '../lib/categories'
import { Gallery } from '../components/Gallery'
import { NotifyForm } from '../components/NotifyForm'
import { Price } from '../components/Price'
import { ProductGrid } from '../components/ProductCard'
import { StockLabel } from '../components/StockLabel'
import { discountPercent } from '../lib/format'
import { useTitle } from '../lib/useTitle'

/** Підпис варіанта: лише те, чим варіанти відрізняються (колір, розмір). */
function variantNames(variants: Variant[]) {
  const sizes = new Set(variants.map((v) => v.size))
  const showSize = sizes.size > 1
  return (v: Variant) => [v.color, showSize ? v.size : null].filter(Boolean).join(' / ') || v.sku || `Варіант ${v.id}`
}
/** Вбудовуємо лише YouTube: інше посилання (помилка в адмінці) просто не показуємо. */
const youtubeId = (url: string | null) =>
  url?.match(/^https:\/\/(?:www\.)?(?:youtube\.com\/watch\?v=|youtu\.be\/)([\w-]{11})/)?.[1] ?? null
const fullLabel = (v: Variant) => [v.color, v.size].filter(Boolean).join(' / ')

export function ProductPage() {
  const { slug } = useParams()
  const { data: product, error, loading } = useApi<ProductDetail>(`/api/products/${encodeURIComponent(slug ?? '')}`)
  useTitle(product ? `${product.name} — купити` : error ? 'Товар не знайдено' : null)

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
  const { items, dispatch } = useCart()
  const [params, setParams] = useSearchParams()
  const firstAvailable = product.variants.find((v) => v.in_stock) ?? product.variants[0]
  // ?variant= — посилання на конкретний колір (з реклами, фіда Google чи від друга).
  const fromUrl = product.variants.find((v) => String(v.id) === params.get('variant'))
  const [selectedId, setSelectedId] = useState((fromUrl ?? firstAvailable).id)
  const [added, setAdded] = useState(false)
  const [demoModel, setDemoModel] = useState<string | null>(null)
  useEffect(() => {
    let current = true
    // Тестовий сайт: моделі, побудовані за фото, лежать поруч із кодом. У справжню збірку вони не потрапляють.
    if (import.meta.env.VITE_DEMO === '1') void import('../demo/models').then((m) => current && setDemoModel(m.demoModel(product.slug)), () => undefined)
    return () => {
      current = false
    }
  }, [product.slug])
  const [qty, setQty] = useState(1)
  const { data: categories } = useCategories()
  const variant = product.variants.find((v) => v.id === selectedId) ?? firstAvailable
  const name = variantNames(product.variants)
  const image = product.images.find((i) => i.variant_id === variant.id) ?? product.images[0]
  const video = youtubeId(product.video_url)
  const discount = discountPercent(variant.price, variant.old_price)
  const inCart = items.some((i) => i.variantId === variant.id)
  useEffect(() => rememberViewed(product.id), [product.id])
  const buyRef = useRef<HTMLDivElement>(null)
  const buyHidden = useOutOfView(buyRef)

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
        qty,
      },
    })
    setAdded(true)
  }

  return (
    <div className="stack">
      <Crumbs path={product.category ? [...parentsOf(categories ?? [], product.category.slug), product.category] : []} current={product.name} />

      <div className="product">
        <Gallery
          images={product.images}
          spin={product.spin}
          model={product.model ?? demoModel}
          alt={product.name}
          activeVariant={variant.id}
          category={product.category?.slug ?? null}
          badge={discount !== null ? <span className="badge badge--sale">−{discount}%</span> : undefined}
        />

        <div className="product__info panel">
          {product.brand && <p className="muted">{product.brand}</p>}
          <div className="product__title">
            <h1>{product.name}</h1>
            <FavoriteButton id={product.id} name={product.name} />
          </div>
          {variant.sku && <p className="muted small">Артикул: {variant.sku}</p>}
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
                        setQty(1)
                        setParams({ variant: String(v.id) }, { replace: true })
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

          <div ref={buyRef}>
            {variant.in_stock && inCart ? (
              <Link to="/cart" className="btn btn-buy btn-buy--done">
                В кошику
              </Link>
            ) : variant.in_stock ? (
              <div className="buy-row">
                {variant.stock > 1 && <QtyInput value={qty} max={variant.stock} onChange={setQty} />}
                <button type="button" className="btn btn-buy" onClick={buy}>
                  Купити
                </button>
              </div>
            ) : product.notify_available ? (
              <NotifyForm key={variant.id} variantId={variant.id} />
            ) : (
              <p className="muted">Цього варіанта зараз немає. Оберіть інший колір або зазирніть пізніше.</p>
            )}
          </div>
          {added && (
            <p role="status" className="added">
              Додано в кошик. <Link to="/cart" className="link-strong">Перейти до кошика →</Link>
            </p>
          )}

          <Specs product={product} variant={variant} />

          {product.description && (
            <section>
              <h2>Опис</h2>
              <p className="description">{product.description}</p>
            </section>
          )}
        </div>
      </div>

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
      <Benefits />
      <Shelf path={`/api/products/${product.slug}/together`} title="Разом купують" />
      <Shelf path={`/api/products/${product.slug}/related`} title="Схожі товари" />
      <RecentlyViewed exclude={product.id} />
      {buyHidden && variant.in_stock && (
        <section className="sticky-buy" aria-label="Швидка покупка">
          <div className="sticky-buy__info">
            <span className="sticky-buy__name">{product.name}</span>
            <Price price={variant.price} oldPrice={variant.old_price} />
          </div>
          {inCart ? (
            <Link to="/cart" className="btn btn-buy btn-buy--done">
              В кошику
            </Link>
          ) : (
            <button type="button" className="btn btn-buy" onClick={buy}>
              Купити
            </button>
          )}
        </section>
      )}
    </div>
  )
}

const SPECS = 6 // довший список згорнуто: на комп'ютері блок покупки має вміщатися в екран

/** Таблиця характеристик — дані з Торгсофту, далі характеристики з Vivat. */
function Specs({ product, variant }: { product: ProductDetail; variant: Variant }) {
  const rows: [string, string][] = []
  if (product.brand) rows.push(['Бренд', product.brand])
  if (product.category) rows.push(['Категорія', product.category.name])
  if (variant.color) rows.push(['Колір', variant.color])
  if (variant.size) rows.push(["Об'єм / розмір", variant.size])
  if (variant.sku) rows.push(['Артикул', variant.sku])
  // Те, що вже показали з наших даних (бренд, колір…), вдруге не повторюємо.
  const shown = new Set(rows.map(([k]) => k.toLowerCase()))
  for (const s of product.specs) if (!shown.has(s.name.toLowerCase())) rows.push([s.name, s.value])
  const [all, setAll] = useState(false)
  if (rows.length === 0) return null
  const long = !all && rows.length > SPECS + 2
  return (
    <section aria-labelledby="specs-title">
      <h2 id="specs-title">Характеристики</h2>
      <dl className="specs">
        {(long ? rows.slice(0, SPECS) : rows).map(([k, v], i) => (
          <div key={i} className="specs__row">
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      {long && (
        <button type="button" className="btn specs__all" onClick={() => setAll(true)}>
          Усі характеристики ({rows.length})
        </button>
      )}
    </section>
  )
}

/** Полиця з товарами; порожню не показуємо. */
function Shelf({ path, title }: { path: string; title: string }) {
  const id = useId()
  const { data } = useApi<ProductListItem[]>(path)
  if (!data || data.length === 0) return null
  return (
    <section className="stack stack--tight" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <ProductGrid items={data.slice(0, 4)} />
    </section>
  )
}

/** true, коли елемент пішов з екрана (для липкої кнопки «Купити» на телефоні). */
function useOutOfView(ref: RefObject<HTMLElement | null>): boolean {
  const [hidden, setHidden] = useState(false)
  useEffect(() => {
    if (!ref.current || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver(([entry]) => setHidden(!entry.isIntersecting))
    io.observe(ref.current)
    return () => io.disconnect()
  }, [ref])
  return hidden
}
