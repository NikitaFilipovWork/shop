import { filled, SHOP } from '../config'
import { usePaymentMethods } from '../lib/usePaymentMethods'

export function Benefits() {
  const methods = usePaymentMethods()
  return (
    <ul className="panel benefits">
      <li>{filled(' ', 'Відправка Новою Поштою', SHOP.shipping)}</li>
      <li>Самовивіз безкоштовно, {SHOP.pickupAddress}</li>
      <li>{methods && !methods.online ? 'Оплата при отриманні' : 'Оплата карткою, Apple Pay, Google Pay'}</li>
      <li>Обмін і повернення протягом 14 днів</li>
    </ul>
  )
}
