import { Link, useParams } from 'react-router-dom'
import { useApi, type OrderView } from '../api'
import { SHOP } from '../config'
import { formatPrice } from '../lib/format'

const STATUS: Record<string, string> = {
  new: 'Нове, очікує підтвердження',
  paid: 'Оплачено',
  processing: 'Комплектується',
  shipped: 'Відправлено',
  completed: 'Виконано',
  cancelled: 'Скасовано',
}

export function OrderPage() {
  const { token } = useParams()
  const { data: order, error, loading } = useApi<OrderView>(`/api/orders/${encodeURIComponent(token ?? '')}`)

  if (error)
    return (
      <div className="panel empty">
        <h1>Замовлення не знайдено</h1>
        <Link to="/" className="link-strong">
          На головну →
        </Link>
      </div>
    )
  if (loading || !order) return <p className="muted">Завантаження…</p>

  return (
    <div className="stack order-page">
      <div className="panel stack stack--tight">
        <h1>Замовлення №{order.number} прийнято</h1>
        <p>
          Статус: <strong>{STATUS[order.status] ?? order.status}</strong>
        </p>
        <p className="muted">Менеджер зв'яжеться з вами найближчим часом. Збережіть номер замовлення.</p>
      </div>
      <div className="panel stack stack--tight">
        <h2>Товари</h2>
        <ul className="summary-list">
          {order.items.map((i, n) => (
            <li key={n}>
              <span>
                {i.product_name}
                {i.variant_label && <span className="muted"> · {i.variant_label}</span>}
                <span className="muted"> × {i.qty}</span>
              </span>
              <span>{formatPrice(i.price * i.qty)}</span>
            </li>
          ))}
        </ul>
        <div className="cart__total">
          <span>Разом</span>
          <strong>{formatPrice(order.total)}</strong>
        </div>
        <h2>Доставка</h2>
        <p>
          {order.delivery.method === 'pickup'
            ? `Самовивіз: ${SHOP.pickupAddress}`
            : `Нова Пошта: ${order.delivery.city_name}, ${order.delivery.warehouse_name}`}
        </p>
      </div>
      <Link to="/catalog" className="link-strong">
        Продовжити покупки →
      </Link>
    </div>
  )
}
