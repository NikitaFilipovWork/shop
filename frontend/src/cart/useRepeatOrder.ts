import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getJson, type OrderView } from '../api'
import type { VariantBrief } from '../lib/cart'
import { useCart } from './CartContext'

/** Покласти товари замовлення в кошик за актуальними цінами. Чого немає — скажемо на сторінці кошика. */
export function useRepeatOrder() {
  const { dispatch } = useCart()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const repeat = async (items: OrderView['items']) => {
    setBusy(true)
    setError('')
    try {
      const ids = items.flatMap((i) => (i.variant_id ? [['ids', String(i.variant_id)]] : []))
      const fresh = ids.length ? await getJson<VariantBrief[]>(`/api/variants?${new URLSearchParams(ids)}`) : []
      const byId = new Map(fresh.map((v) => [v.id, v]))
      const missing: string[] = []
      let added = 0
      for (const i of items) {
        const v = i.variant_id ? byId.get(i.variant_id) : undefined
        if (!v || v.stock <= 0) {
          missing.push(i.product_name)
          continue
        }
        added += 1
        dispatch({
          type: 'add',
          item: {
            variantId: v.id,
            productSlug: v.product_slug,
            name: v.name,
            variantLabel: v.label,
            price: v.price,
            image: v.image,
            stock: v.stock,
            qty: i.qty,
          },
        })
      }
      if (added > 0) navigate('/cart', { state: { missing } })
      else setError('На жаль, цих товарів уже немає в наявності.')
    } catch {
      setError('Не вдалося перевірити наявність. Спробуйте ще раз.')
    } finally {
      setBusy(false)
    }
  }

  return { repeat, busy, error }
}
