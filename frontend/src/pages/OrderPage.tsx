import { useCallback, useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError, getJson, type OrderView } from '../api'
import { PAYMENT, filled, SHOP } from '../config'
import { useRepeatOrder } from '../cart/useRepeatOrder'
import { formatPrice } from '../lib/format'
import { isCod, isReadyForPickup, statusText, statusTitle } from '../lib/orderStatus'
import { payOrder } from '../lib/payment'
import { useTitle } from '../lib/useTitle'

/** Оплата не вдалася (failure, error) або рахунок monobank прострочено (expired). */
const FAILED = new Set(['failure', 'error', 'expired'])
/** Після повернення зі сторінки оплати перевіряємо статус кожні 2,5 с, поки не мине 30 с. */
const POLL_MS = 2500
const POLL_TRIES = 12
/** Після стількох перевірок без відповіді просимо сервер самому спитати банк (сповіщення могло загубитися). */
const ASK_BANK_AFTER = 2

type SoldOut = { label: string; requested: number; available: number }

export function OrderPage() {
  const { token = '' } = useParams()
  const [search] = useSearchParams()
  const returnedFromPayment = search.get('payment') === '1'

  const [order, setOrder] = useState<OrderView | null>(null)
  const [notFound, setNotFound] = useState(false)
  const [loadFailed, setLoadFailed] = useState(false)
  const [tries, setTries] = useState(0)
  const [paying, setPaying] = useState(false)
  const [payError, setPayError] = useState('')
  const [soldOut, setSoldOut] = useState<SoldOut[]>([])
  const { repeat, busy: repeating, error: repeatError } = useRepeatOrder()
  useTitle(order ? `Замовлення №${order.number}` : 'Замовлення')

  const load = useCallback(
    (signal?: AbortSignal, askBank = false) =>
      getJson<OrderView>(`/api/orders/${encodeURIComponent(token)}${askBank ? '?check=1' : ''}`, signal)
        .then((o) => {
          setOrder(o)
          setLoadFailed(false)
        })
        .catch((e: Error) => {
          if (e.name === 'AbortError') return
          // «Не знайдено» — лише коли сервер так і відповів. Збій мережі під час перевірки оплати
          // не ховає замовлення: наступна перевірка спробує ще раз.
          if (e instanceof ApiError && e.status === 404) setNotFound(true)
          else setLoadFailed(true)
        }),
    [token],
  )

  useEffect(() => {
    const ctrl = new AbortController()
    load(ctrl.signal)
    return () => ctrl.abort()
  }, [load])

  // Платіжний сервіс повертає покупця раніше, ніж нам приходить підтвердження: трохи чекаємо.
  const waiting =
    returnedFromPayment &&
    order !== null &&
    !isCod(order) &&
    order.status === 'new' &&
    !FAILED.has(order.payment_status ?? '') &&
    tries < POLL_TRIES
  useEffect(() => {
    if (!waiting) return
    const t = setTimeout(() => load(undefined, tries >= ASK_BANK_AFTER).finally(() => setTries((n) => n + 1)), POLL_MS)
    return () => clearTimeout(t)
  }, [waiting, tries, load])

  const pay = async () => {
    setPaying(true)
    setPayError('')
    setSoldOut([])
    try {
      await payOrder(token)
    } catch (e) {
      setPaying(false)
      if (e instanceof ApiError && e.status === 503)
        setPayError(`Онлайн-оплата тимчасово недоступна. Зателефонуйте нам: ${SHOP.phone}`)
      else if (e instanceof ApiError && e.status === 502)
        setPayError('Платіжний сервіс не відповідає. Спробуйте ще раз за хвилину.')
      else if (e instanceof ApiError && e.status === 409) {
        const items = (e.body as { detail?: { items?: SoldOut[] } } | null)?.detail?.items
        if (items?.length) setSoldOut(items)
        else load() // уже оплачено або скасовано — покажемо справжній статус
      }
      else setPayError('Не вдалося перейти до оплати. Спробуйте ще раз.')
    }
  }

  if (notFound)
    return (
      <div className="panel empty">
        <h1>Замовлення не знайдено</h1>
        <Link to="/" className="link-strong">
          На головну →
        </Link>
      </div>
    )
  if (!order)
    return loadFailed ? (
      <div className="panel empty">
        <h1>Не вдалося завантажити замовлення</h1>
        <button type="button" className="btn btn--ghost" onClick={() => load()}>
          Спробувати ще раз
        </button>
      </div>
    ) : (
      <p className="muted">Завантаження…</p>
    )

  const paid = order.status !== 'new' && order.status !== 'cancelled'
  const failed = FAILED.has(order.payment_status ?? '')
  const cod = isCod(order)
  const canPay = order.status === 'new' && !waiting && !cod

  return (
    <div className="stack order-page">
      <div className="panel stack stack--tight">
        <h1>
          Замовлення №{order.number} {statusTitle(order)}
        </h1>
        <p>
          Статус: <strong>{statusText(order)}</strong>
        </p>
        {order.ttn ? (
          <p className="notice notice--ok">
            Замовлення відправлено Новою Поштою. Номер накладної:{' '}
            <a
              href={`https://novaposhta.ua/tracking/?cargo_number=${encodeURIComponent(order.ttn)}`}
              target="_blank"
              rel="noopener noreferrer"
              className="link-strong"
            >
              {order.ttn}
            </a>{' '}
            — натисніть, щоб відстежити посилку.
          </p>
        ) : (
          paid && <p className="notice notice--ok">{paidNotice(order)}</p>
        )}
        {cod && order.status === 'new' && (
          <p className="notice notice--ok">Дякуємо! Замовлення прийнято, платити зараз не потрібно.</p>
        )}
        {order.status === 'cancelled' && (
          <p className="notice">
            Замовлення скасовано. Якщо ви його вже оплатили або не просили скасовувати — зателефонуйте нам: {SHOP.phone}.
          </p>
        )}
        {(paid || order.status === 'cancelled') && (
          <button type="button" className="btn btn--ghost" onClick={() => repeat(order.items)} disabled={repeating}>
            Повторити замовлення
          </button>
        )}
        {waiting && (
          <p className="notice" role="status">
            Перевіряємо оплату… Зазвичай це займає кілька секунд.
          </p>
        )}
        {canPay && failed && (
          <p className="notice notice--error" role="alert">
            Оплата не пройшла. Гроші не списано. Спробуйте ще раз або іншою карткою.
          </p>
        )}
        {canPay && !failed && returnedFromPayment && (
          <p className="notice" role="status">
            Ми ще не отримали підтвердження оплати. Якщо гроші вже списано, не платіть вдруге: зателефонуйте нам,{' '}
            {SHOP.phone}.
          </p>
        )}
        {canPay && (
          <div className="stack stack--tight">
            <button type="button" className="btn btn-buy" onClick={pay} disabled={paying}>
              {failed ? 'Спробувати ще раз' : `Оплатити ${formatPrice(order.total)} карткою`}
            </button>
            <p className="muted">Безпечна оплата через {PAYMENT.name} ({PAYMENT.bank}): Visa, Mastercard, Apple Pay, Google Pay.</p>
          </div>
        )}
        {soldOut.length > 0 && (
          <div className="alert" role="alert">
            <p>Поки замовлення чекало на оплату, частину товарів розкупили. Гроші не списано.</p>
            <ul>
              {soldOut.map((i) => (
                <li key={i.label}>
                  {i.available > 0 ? `${i.label}: залишилось ${i.available} шт, у замовленні ${i.requested}` : `${i.label}: немає в наявності`}
                </li>
              ))}
            </ul>
            <p>Оформіть нове замовлення з тим, що є, або зателефонуйте нам: {SHOP.phone}.</p>
            <button type="button" className="btn btn--ghost" onClick={() => repeat(order.items)} disabled={repeating}>
              Зібрати кошик з того, що є
            </button>
          </div>
        )}
        {repeatError && (
          <p className="error" role="alert">
            {repeatError}
          </p>
        )}
        {payError && (
          <p className="error" role="alert">
            {payError}
          </p>
        )}
      </div>
      <div className="panel stack stack--tight">
        <h2>Товари</h2>
        <ul className="summary-list">
          {order.items.map((i, n) => (
            <li key={n}>
              <span>
                {i.product_name}
                {i.variant_label && <span className="muted"> · {i.variant_label}</span>}
                <span className="muted">{'\u00a0×\u00a0'}{i.qty}</span>
              </span>
              <span>{formatPrice(i.price * i.qty)}</span>
            </li>
          ))}
        </ul>
        <div className="cart__total">
          <span>Разом</span>
          <strong>{formatPrice(order.total)}</strong>
        </div>
        {cod && order.status !== 'completed' && order.status !== 'cancelled' && (
          <p>
            Оплата: <strong>при отриманні</strong>
          </p>
        )}
        <h2>Доставка</h2>
        <p>
          {order.delivery.method === 'pickup'
            ? `Самовивіз: ${SHOP.pickupAddress}`
            : `Нова Пошта: ${order.delivery.city_name}, ${order.delivery.warehouse_name}`}
        </p>
      </div>
      <NextSteps order={order} paid={paid} />
      <Link to="/catalog" className="link-strong">
        Продовжити покупки →
      </Link>
    </div>
  )
}

function paidNotice(order: OrderView): string {
  if (isReadyForPickup(order)) return 'Замовлення зібрано — його можна забрати.'
  if (order.status === 'completed') return 'Дякуємо за покупку!'
  if (order.status === 'shipped') return 'Замовлення відправлено Новою Поштою.'
  if (isCod(order) && order.status !== 'paid') return 'Замовлення підтверджено, ми його збираємо.'
  return "Дякуємо! Оплату отримано. Менеджер зв'яжеться з вами найближчим часом."
}

/** Що далі — як у великих магазинах: покупець знає, чого чекати. */
function NextSteps({ order, paid }: { order: OrderView; paid: boolean }) {
  if (order.status === 'cancelled' || order.status === 'completed') return null
  const pickup = order.delivery.method === 'pickup'
  const cod = isCod(order)
  const sent = order.status === 'shipped' // відправлено або чекає на видачу
  return (
    <section className="panel stack stack--tight" aria-labelledby="next-title">
      <h2 id="next-title">Що далі</h2>
      <ol className="next-steps">
        {!paid && cod && <li>Менеджер зателефонує вам і підтвердить замовлення.</li>}
        {!paid && !cod && (
          <li>
            Оплатіть замовлення карткою — після оплати ми почнемо його збирати. Неоплачене замовлення скасується через{' '}
            {SHOP.unpaidDays} дні.
          </li>
        )}
        {pickup ? (
          <>
            {!sent && <li>Ми зберемо замовлення й повідомимо, коли воно буде зібране.</li>}
            <li>
              Заберіть його за адресою: {filled(', ', SHOP.pickupAddress, SHOP.hours)}. Назвіть номер замовлення №{order.number}.{cod && ' Оплатите в магазині.'}
            </li>
          </>
        ) : (
          <>
            {!sent && <li>Ми відправимо замовлення Новою Поштою{cod ? ' після підтвердження' : SHOP.shipping && ` ${SHOP.shipping}`}.</li>}
            {!order.ttn && <li>Нова Пошта надішле SMS з номером накладної — за ним можна відстежувати посилку.</li>}
            <li>
              Отримайте посилку у відділенні чи поштоматі з паспортом або кодом з застосунку.
              {cod && ' Там же оплатите замовлення.'}
            </li>
          </>
        )}
      </ol>
      <p className="muted small">
        Питання щодо замовлення: {SHOP.phone}. Це замовлення збережене в «Мої замовлення» на цьому пристрої.
      </p>
    </section>
  )
}
