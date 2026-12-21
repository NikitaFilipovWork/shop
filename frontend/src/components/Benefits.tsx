import { SHOP } from '../config'

export function Benefits() {
  return (
    <ul className="panel benefits">
      <li>Відправка Новою Поштою {SHOP.shipping}</li>
      <li>Самовивіз безкоштовно, {SHOP.pickupAddress}</li>
      <li>Оплата карткою, Apple Pay, Google Pay</li>
      <li>Обмін і повернення протягом 14 днів</li>
    </ul>
  )
}
