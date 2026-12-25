import { filled, SHOP } from '../config'
import { usePaymentMethods } from '../lib/usePaymentMethods'

/** Про магазин — на аркуші в клітинку. Усі дані з config.ts; порожнє не показуємо. */
export function ShopBlock() {
  const methods = usePaymentMethods()
  return (
    <section className="notebook" aria-labelledby="shop-title">
      <h2 id="shop-title" className="script">
        Наш магазин
      </h2>
      <div className="notebook__main">
        <p className="notebook__address">{SHOP.pickupAddress}</p>
        <p className="notebook__contacts">
          <a href={SHOP.phoneHref}>{SHOP.phone}</a>
          <span>{SHOP.hours}</span>
        </p>
      </div>
      <ul className="notebook__facts">
        <li>Самовивіз безкоштовно</li>
        <li>{filled(' ', 'Відправка Новою Поштою', SHOP.shipping)}</li>
        <li>{methods && !methods.online ? 'Оплата при отриманні' : 'Оплата карткою, Apple Pay, Google Pay'}</li>
        <li>Обмін і повернення протягом 14 днів</li>
      </ul>
    </section>
  )
}
