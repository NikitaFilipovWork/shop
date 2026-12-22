import { Link } from 'react-router-dom'
import { useApi, type OrderView } from '../api'
import { SHOP } from '../config'
import { formatPrice } from '../lib/format'
import { loadMyOrders } from '../lib/myOrders'
import { statusText } from '../lib/orderStatus'
import { useTitle } from '../lib/useTitle'

const date = (iso: string) => {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('uk-UA', { day: 'numeric', month: 'long', year: 'numeric' })
}

/** Статус беремо з магазину: у браузері збережено лише номер і посилання. */
function Status({ token }: { token: string }) {
  const { data } = useApi<OrderView>(`/api/orders/${encodeURIComponent(token)}`)
  return data && <span className="order-status">{statusText(data)}</span>
}

export function MyOrdersPage() {
  useTitle('Мої замовлення')
  const orders = loadMyOrders()

  return (
    <div className="panel stack info-page">
      <h1>Мої замовлення</h1>
      {orders.length === 0 ? (
        <p className="muted">
          Ви ще нічого не замовляли з цього пристрою. Якщо замовляли з іншого — зателефонуйте нам: {SHOP.phone}.
        </p>
      ) : (
        <>
          <p className="muted">Замовлення, оформлені з цього пристрою. Натисніть, щоб побачити статус або оплатити.</p>
          <ul className="my-orders" aria-label="Замовлення">
            {orders.map((o) => (
              <li key={o.token}>
                <Link to={`/order/${o.token}`} className="link-strong">
                  Замовлення №{o.number}
                </Link>
                <span className="muted">{date(o.created)}</span>
                <Status token={o.token} />
                <strong>{formatPrice(o.total)}</strong>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
