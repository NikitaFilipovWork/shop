/** Перехід на сторінку оплати LiqPay.
 *  LiqPay приймає лише POST-форму з полями data і signature, тож створюємо
 *  невидиму форму й відправляємо її: браузер переходить на сайт LiqPay. */
import { postJson } from '../api'

export type CheckoutForm = { action: string; data: string; signature: string }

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

/** Попросити бекенд підписати платіж і перейти на LiqPay. */
export async function payOrder(token: string) {
  const form = await postJson<CheckoutForm>(`/api/orders/${encodeURIComponent(token)}/payment`, {})
  submitToLiqPay(form)
}
