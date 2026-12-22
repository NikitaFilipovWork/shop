import { discountPercent, formatPrice } from '../lib/format'

/** Ціна: зі знижкою — червона, поруч закреслена стара. */
export function Price({
  price,
  oldPrice,
  large,
  from,
}: {
  price: number
  oldPrice: number | null
  large?: boolean
  from?: boolean
}) {
  const sale = discountPercent(price, oldPrice) !== null
  return (
    <div className={`price${large ? ' price--large' : ''}`}>
      {from && <span className="price__from">від</span>}
      <span className={`price__now${sale ? ' price__now--sale' : ''}`}>{formatPrice(price)}</span>
      {sale && <s className="price__old">{formatPrice(oldPrice!)}</s>}
    </div>
  )
}
