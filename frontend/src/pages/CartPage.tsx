import { Link, useLocation } from 'react-router-dom'
import { useCart } from '../cart/CartContext'
import { useCartSync } from '../cart/useCartSync'
import { ProductGlyph } from '../components/icons'
import { Popular } from '../components/Popular'
import { RecentlyViewed } from '../components/RecentlyViewed'
import { formatPrice } from '../lib/format'
import { isAvailable } from '../lib/cart'
import { useTitle } from '../lib/useTitle'

export function CartPage() {
  useTitle('Кошик')
  const { items, total, dispatch } = useCart()
  const { priceChanged } = useCartSync()
  // Прийшли з «Повторити замовлення»: чогось уже немає.
  const missing = (useLocation().state as { missing?: string[] } | null)?.missing ?? []
  const unavailable = items.filter((i) => !isAvailable(i))

  if (items.length === 0) {
    return (
      <div className="stack">
        <div className="panel empty">
          <h1>Кошик порожній</h1>
          <Link to="/catalog" className="link-strong">
            До каталогу →
          </Link>
        </div>
        <RecentlyViewed />
        <Popular />
      </div>
    )
  }

  return (
    <div className="stack">
      <h1>Кошик</h1>
      {missing.length > 0 && (
        <p className="notice" role="status">
          Не додали, бо вже немає в наявності: {missing.join(', ')}.
        </p>
      )}
      {priceChanged.length > 0 && (
        <p className="notice" role="status">
          Ціна змінилася: {priceChanged.join(', ')}. У кошику вже актуальна ціна.
        </p>
      )}
      <div className="cart">
        <ul className="panel cart__items">
          {items.map((i) => {
            const available = isAvailable(i)
            return (
              <li key={i.variantId} className={`cart__item${available ? '' : ' cart__item--out'}`}>
                <div className="cart__thumb">
                  {i.image ? <img src={i.image} alt="" /> : <ProductGlyph category={null} size={40} />}
                </div>
                <div className="cart__name">
                  <Link to={`/product/${i.productSlug}`}>{i.name}</Link>
                  {i.variantLabel && <span className="muted">{i.variantLabel}</span>}
                  {!available && <span className="stock stock--none">Немає в наявності</span>}
                </div>
                {available ? (
                  <div className="qty">
                    <button
                      type="button"
                      aria-label="Менше"
                      disabled={i.qty <= 1}
                      onClick={() => dispatch({ type: 'setQty', variantId: i.variantId, qty: i.qty - 1 })}
                    >
                      −
                    </button>
                    <input
                      type="number"
                      aria-label="Кількість"
                      min={1}
                      max={i.stock}
                      value={i.qty}
                      onChange={(e) =>
                        dispatch({ type: 'setQty', variantId: i.variantId, qty: Number(e.target.value) || 1 })
                      }
                    />
                    <button
                      type="button"
                      aria-label="Більше"
                      disabled={i.qty >= i.stock}
                      onClick={() => dispatch({ type: 'setQty', variantId: i.variantId, qty: i.qty + 1 })}
                    >
                      +
                    </button>
                  </div>
                ) : (
                  <span />
                )}
                <strong className="cart__sum">{available ? formatPrice(i.price * i.qty) : '—'}</strong>
                <button type="button" className="link-button" onClick={() => dispatch({ type: 'remove', variantId: i.variantId })}>
                  Видалити
                </button>
              </li>
            )
          })}
        </ul>
        <div className="panel cart__summary">
          <div className="cart__total">
            <span>Разом</span>
            <strong data-testid="cart-total">{formatPrice(total)}</strong>
          </div>
          <p className="muted">Вартість доставки — за тарифами Нової Пошти, самовивіз безкоштовно.</p>
          {unavailable.length > 0 ? (
            <p className="alert" role="alert">
              Деяких товарів уже немає в наявності. Приберіть їх із кошика, щоб оформити замовлення.
            </p>
          ) : (
            <Link to="/checkout" className="btn btn-buy">
              Оформити замовлення
            </Link>
          )}
          <Link to="/catalog" className="link-strong">
            ← Продовжити покупки
          </Link>
        </div>
      </div>
    </div>
  )
}
