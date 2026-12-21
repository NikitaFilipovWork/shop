/** Перехід на сторінку оплати.
 *  Бекенд відповідає одним із двох варіантів (поле kind):
 *  - redirect — monobank: просто відкриваємо сторінку оплати за посиланням;
 *  - form — LiqPay: він приймає лише POST-форму з полями data і signature,
 *    тож створюємо невидиму форму й відправляємо її. */
import { postJson } from '../api'

export type CheckoutForm = { kind: 'form'; action: string; data: string; signature: string }
export type CheckoutRedirect = { kind: 'redirect'; url: string }
export type Checkout = CheckoutForm | CheckoutRedirect

/** Обгортка над переходом на іншу сторінку: у тестах її підміняють. */
export const browser = {
  assign(url: string) {
    window.location.assign(url)
  },
}

export function submitToLiqPay(form: CheckoutForm) {
  const el = document.createElement('form')
  el.method = 'post'
  el.action = form.action
  el.acceptCharset = 'utf-8'
  el.style.display = 'none'
  for (const [name, value] of [
    ['data', form.data],
    ['signature', form.signature],
  ]) {
    const input = document.createElement('input')
    input.type = 'hidden'
    input.name = name
    input.value = value
    el.appendChild(input)
  }
  document.body.appendChild(el)
  el.submit()
}

/** Попросити бекенд створити платіж і перейти на сторінку оплати. */
export async function payOrder(token: string) {
  const checkout = await postJson<Checkout>(`/api/orders/${encodeURIComponent(token)}/payment`, {})
  if (checkout.kind === 'redirect') browser.assign(checkout.url)
  else submitToLiqPay(checkout)
}
