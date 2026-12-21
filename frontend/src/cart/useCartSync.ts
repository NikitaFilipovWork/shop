import { useEffect, useState } from 'react'
import { getJson } from '../api'
import type { VariantBrief } from '../lib/cart'
import { useCart } from './CartContext'

/** Звірити кошик з магазином: актуальні ціни й залишки.
 *  Повертає назви товарів, у яких змінилася ціна. Якщо магазин не відповів — кошик лишається як був. */
export function useCartSync(): { priceChanged: string[] } {
  const { items, dispatch } = useCart()
  const [priceChanged, setPriceChanged] = useState<string[]>([])
  const ids = items.map((i) => i.variantId).sort((a, b) => a - b).join(',')

  useEffect(() => {
    if (!ids) return
    const ctrl = new AbortController()
    const query = new URLSearchParams(ids.split(',').map((id) => ['ids', id]))
    getJson<VariantBrief[]>(`/api/variants?${query}`, ctrl.signal)
      .then((fresh) => {
        const byId = new Map(fresh.map((v) => [v.id, v]))
        setPriceChanged(
          items.filter((i) => byId.has(i.variantId) && byId.get(i.variantId)!.price !== i.price).map((i) => i.name),
        )
        dispatch({ type: 'sync', variants: fresh })
      })
      .catch(() => {})
    return () => ctrl.abort()
    // Звіряємо лише коли змінився склад кошика, а не кількість.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ids])

  return { priceChanged }
}
