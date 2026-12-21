import { discountPercent, formatPrice } from '../lib/format'

/** Ціна: зі знижкою — червона, поруч закреслена стара. */
export function Price({ price, oldPrice, large }: { price: number; oldPrice: number | null; large?: boolean }) {
  const sale = discountPercent(price, oldPrice) !== null
  return (
    <div className={`price${large ? ' price--large' : ''}`}>
      <span className={`price__now${sale ? ' price__now--sale' : ''}`}>{formatPrice(price)}</span>
      {sale && <s className="price__old">{formatPrice(oldPrice!)}</s>}
    </div>
  )
}
