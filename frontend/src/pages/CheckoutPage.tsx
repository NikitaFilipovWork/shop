import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, postJson, type OrderCreated, type OrderRequest, type PaymentMethod, type StockProblem } from '../api'
import { useCart } from '../cart/CartContext'
import { useCartSync } from '../cart/useCartSync'
import { NovaPoshtaPicker, type NpChoice } from '../components/NovaPoshtaPicker'
import { PAYMENT, SHOP } from '../config'
import { formatPrice } from '../lib/format'
import { isAvailable } from '../lib/cart'
import { loadCustomer, saveCustomer } from '../lib/customer'
import { rememberOrder } from '../lib/myOrders'
import { cityLabel } from '../lib/address'
import { normalizeUaPhone } from '../lib/phone'
import { usePaymentMethods } from '../lib/usePaymentMethods'
import { useTitle } from '../lib/useTitle'

type Errors = Partial<Record<'name' | 'phone' | 'email' | 'delivery' | 'form', string>>

export function CheckoutPage() {
  useTitle('Оформлення замовлення')
  const { items, total, dispatch } = useCart()
  useCartSync()
  const navigate = useNavigate()
  // Як у великих магазинах: контакти й адреса з минулого замовлення вже заповнені.
  const [saved] = useState(loadCustomer)
  const [name, setName] = useState(saved.name)
  const [phone, setPhone] = useState(saved.phone)
  const [email, setEmail] = useState(saved.email)
  const [comment, setComment] = useState('')
  const [method, setMethod] = useState<'nova_poshta' | 'pickup'>(saved.method)
  const [np, setNp] = useState<NpChoice>(saved.np)
  const methods = usePaymentMethods()
  const [chosen, setChosen] = useState<PaymentMethod | null>(null)
  // Поки покупець не обрав сам: карткою, а якщо онлайн-оплату ще не підключено — при отриманні.
  const payment: PaymentMethod = chosen ?? (methods && !methods.online && methods.cod ? 'cod' : 'online')
  const [errors, setErrors] = useState<Errors>({})
  const [stockProblems, setStockProblems] = useState<StockProblem[]>([])
  const [sending, setSending] = useState(false)

  if (items.length === 0) {
    return (
      <div className="panel empty">
        <h1>Кошик порожній</h1>
        <Link to="/catalog" className="link-strong">
          До каталогу →
        </Link>
      </div>
    )
  }

  const validate = (): Errors => {
    const e: Errors = {}
    if (name.trim().length < 2) e.name = "Вкажіть ім'я та прізвище"
    if (!normalizeUaPhone(phone)) e.phone = 'Вкажіть український номер, наприклад 067 123 45 67'
    if (email.trim() && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) e.email = 'Перевірте email'
    if (method === 'nova_poshta' && !(np.city?.name.trim() && np.warehouse?.name.trim())) e.delivery = 'Оберіть місто й відділення Нової Пошти'
    return e
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const found = validate()
    setErrors(found)
    setStockProblems([])
    if (Object.keys(found).length > 0) return

    const order: OrderRequest = {
      customer: { name: name.trim(), phone: normalizeUaPhone(phone)!, email: email.trim() || null },
      delivery:
        method === 'pickup'
          ? { method: 'pickup' }
          : {
              method: 'nova_poshta',
              city_ref: np.city!.ref || null,
              city_name: cityLabel(np.city!),
              warehouse_ref: np.warehouse!.ref || null,
              warehouse_name: np.warehouse!.name.trim(),
            },
      payment_method: payment,
      comment: comment.trim(),
      items: items.map((i) => ({ variant_id: i.variantId, qty: i.qty })),
    }

    setSending(true)
    try {
      const created = await postJson<OrderCreated>('/api/orders', order)
      rememberOrder({ number: created.number, token: created.token, total: created.total, created: new Date().toISOString() })
      saveCustomer({ name: name.trim(), phone: phone.trim(), email: email.trim(), method, np })
      dispatch({ type: 'clear' })
      navigate(`/order/${created.token}`)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        const detail = (err.body as { detail?: { items?: StockProblem[] } })?.detail
        setStockProblems(detail?.items ?? [])
      } else {
        const detail = err instanceof ApiError && err.status === 429 ? (err.body as { detail?: string } | null)?.detail : null
        setErrors({ form: detail ?? 'Не вдалося оформити замовлення. Перевірте дані й спробуйте ще раз.' })
      }
    } finally {
      setSending(false)
    }
  }

  const field = (key: keyof Errors) => ({
    'aria-invalid': errors[key] ? true : undefined,
    'aria-describedby': errors[key] ? `err-${key}` : undefined,
  })

  return (
    <div className="stack">
      <h1>Оформлення замовлення</h1>
      <form className="checkout" onSubmit={submit} noValidate>
        <div className="stack stack--tight">
          <fieldset className="panel form-section">
            <legend>Контакти</legend>
            <div className="field">
              <label htmlFor="name">Ім'я та прізвище</label>
              <input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} {...field('name')} />
              {errors.name && <p id="err-name" className="error">{errors.name}</p>}
            </div>
            <div className="field">
              <label htmlFor="phone">Телефон</label>
              <input id="phone" type="tel" autoComplete="tel" placeholder="067 123 45 67" value={phone} onChange={(e) => setPhone(e.target.value)} {...field('phone')} />
              {errors.phone && <p id="err-phone" className="error">{errors.phone}</p>}
            </div>
            <div className="field">
              <label htmlFor="email">Email (необов'язково)</label>
              <input id="email" type="text" inputMode="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} {...field('email')} />
              {errors.email && <p id="err-email" className="error">{errors.email}</p>}
            </div>
          </fieldset>

          <fieldset className="panel form-section">
            <legend>Доставка</legend>
            <div className="delivery-options">
              <label className="option">
                <input type="radio" name="delivery" checked={method === 'nova_poshta'} onChange={() => setMethod('nova_poshta')} />
                <span>
                  <strong>Нова Пошта</strong>
                  <span className="muted">Відділення або поштомат, за тарифами перевізника</span>
                </span>
              </label>
              <label className="option">
                <input type="radio" name="delivery" checked={method === 'pickup'} onChange={() => setMethod('pickup')} />
                <span>
                  <strong>Самовивіз</strong>
                  <span className="muted">Безкоштовно, {SHOP.pickupAddress}</span>
                </span>
              </label>
            </div>
            {method === 'nova_poshta' && <NovaPoshtaPicker value={np} onChange={setNp} />}
            {errors.delivery && <p className="error">{errors.delivery}</p>}
          </fieldset>

          <fieldset className="panel form-section">
            <legend>Оплата</legend>
            {methods === null && <p className="muted">Завантаження…</p>}
            <div className="delivery-options">
              {methods?.online && (
                <label className="option">
                  <input type="radio" name="payment" checked={payment === 'online'} onChange={() => setChosen('online')} />
                  <span>
                    <strong>Карткою онлайн</strong>
                    <span className="muted">Через {PAYMENT.name}: Visa, Mastercard, Apple Pay, Google Pay</span>
                    {import.meta.env.VITE_DEMO === '1' && <span className="muted">Тестова оплата: гроші не списуються</span>}
                  </span>
                </label>
              )}
              {methods?.cod && (
                <label className="option">
                  <input type="radio" name="payment" checked={payment === 'cod'} onChange={() => setChosen('cod')} />
                  <span>
                    <strong>При отриманні</strong>
                    <span className="muted">
                      {method === 'pickup' ? 'У магазині, коли забиратимете' : 'Коли забиратимете посилку. Перевізник бере комісію за переказ коштів'}
                    </span>
                  </span>
                </label>
              )}
            </div>
          </fieldset>

          <div className="panel form-section">
            <div className="field">
              <label htmlFor="comment">Коментар до замовлення</label>
              <textarea id="comment" rows={3} maxLength={1000} value={comment} onChange={(e) => setComment(e.target.value)} />
            </div>
          </div>
        </div>

        <aside className="panel checkout__summary">
          <h2>Ваше замовлення</h2>
          <ul className="summary-list">
            {items.map((i) => (
              <li key={i.variantId}>
                <span>
                  {i.name}
                  {i.variantLabel && <span className="muted"> · {i.variantLabel}</span>}
                  <span className="muted">{'\u00a0×\u00a0'}{i.qty}</span>
                </span>
                <span>{formatPrice(i.price * i.qty)}</span>
              </li>
            ))}
          </ul>
          <div className="cart__total">
            <span>Разом</span>
            <strong data-testid="checkout-total">{formatPrice(total)}</strong>
          </div>
          {stockProblems.length > 0 && (
            <div className="alert" role="alert">
              <p>Частини товарів уже немає в потрібній кількості:</p>
              <ul>
                {stockProblems.map((p) => {
                  const it = items.find((i) => i.variantId === p.variant_id)
                  const label = it ? `${it.name}${it.variantLabel ? ` (${it.variantLabel})` : ''}` : `Товар ${p.variant_id}`
                  return <li key={p.variant_id}>{p.available > 0 ? `${label}: залишилось ${p.available} шт` : `${label}: немає в наявності`}</li>
                })}
              </ul>
              <Link to="/cart" className="link-strong">
                Змінити кошик →
              </Link>
            </div>
          )}
          {errors.form && (
            <p className="alert" role="alert">
              {errors.form}
            </p>
          )}
          {items.some((i) => !isAvailable(i)) && (
            <div className="alert" role="alert">
              <p>Деяких товарів уже немає в наявності.</p>
              <Link to="/cart" className="link-strong">
                Змінити кошик →
              </Link>
            </div>
          )}
          <button type="submit" className="btn btn-buy" disabled={sending || methods === null || items.some((i) => !isAvailable(i))}>
            {sending ? 'Надсилаємо…' : 'Підтвердити замовлення'}
          </button>
          <p className="muted small">
            {payment === 'online' ? `Далі — оплата карткою через ${PAYMENT.name}.` : 'Менеджер зателефонує, щоб підтвердити замовлення.'} Підтверджуючи замовлення, ви
            погоджуєтесь з <Link to="/offer">умовами оферти</Link>.
          </p>
        </aside>
      </form>
    </div>
  )
}
