import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import type { ShowcaseItem } from '../api'
import { useCart } from '../cart/CartContext'
import { Paper } from '../components/Paper'
import { formatPrice } from '../lib/format'
import { chosen, loadChoice, next, saveChoice, type Choice, type Slot } from './kit'
import { useTurn } from './useTurn'

const LEAVE_MS = 450

function Sheet({ item, slot, leaving }: { item: ShowcaseItem; slot: Slot; leaving?: boolean }) {
  const { image, photo } = item.offer
  // Рюкзак на аркуші великий: на чітких екранах мініатюри 480 px замало.
  const large = slot.key === 'backpack' && photo !== image
  return (
    <Link
      to={`/product/${item.slug}`}
      tabIndex={-1}
      draggable={false}
      className={`sheet sheet--${slot.key}${leaving ? ' sheet--leaving' : ''}`}
    >
      <Paper
        category={slot.category}
        src={image}
        srcSet={large ? `${image} 480w, ${photo} 1600w` : undefined}
        sizes={large ? '(max-width: 899px) 150px, 380px' : undefined}
        fetchPriority={slot.key === 'backpack' ? 'high' : undefined}
      />
    </Link>
  )
}

/** Одне місце на столі: старий аркуш відлітає, новий лягає на його місце. */
function Place({ slot, item }: { slot: Slot; item: ShowcaseItem | null }) {
  const [shown, setShown] = useState(item)
  const [old, setOld] = useState<ShowcaseItem | null>(null)
  if (item?.id !== shown?.id) {
    setOld(shown)
    setShown(item)
  }
  useEffect(() => {
    if (!old) return
    const timer = setTimeout(() => setOld(null), LEAVE_MS)
    return () => clearTimeout(timer)
  }, [old])
  return (
    <>
      {old && old.id !== item?.id && <Sheet key={`old-${old.id}`} slot={slot} item={old} leaving />}
      {item && <Sheet key={item.id} slot={slot} item={item} />}
    </>
  )
}

export function Kit({ slots }: { slots: Slot[] }) {
  const [choice, setChoice] = useState<Choice>(loadChoice)
  const { items: cart, dispatch } = useCart()
  const { ref, handlers } = useTurn<HTMLDivElement>()

  // Натиснута кнопка зникає (прибрали, додали, купили) — фокус переходить на ту, що стала на її місце.
  const panel = useRef<HTMLDivElement>(null)
  const focusOn = useRef<string | null>(null)
  useEffect(() => {
    if (!focusOn.current) return
    panel.current?.querySelector<HTMLElement>(focusOn.current)?.focus()
    focusOn.current = null
  })

  const put = (key: string, id: number | null) => {
    const changed = { ...choice, [key]: id }
    setChoice(changed)
    saveChoice(changed)
  }

  const picked = slots.map((slot) => ({ slot, item: chosen(slot, choice) }))
  const kit = picked.flatMap(({ item }) => item ?? [])
  const total = kit.reduce((sum, i) => sum + i.offer.price, 0)
  const missing = kit.filter((i) => !cart.some((c) => c.variantId === i.offer.variant_id))

  const buy = () => {
    focusOn.current = '.kit__buy'
    // Те, що вже лежить у кошику, вдруге не додаємо.
    for (const { slug, name, offer } of missing) {
      dispatch({
        type: 'add',
        item: {
          variantId: offer.variant_id,
          productSlug: slug,
          name,
          variantLabel: offer.label,
          price: offer.price,
          image: offer.image,
          stock: offer.stock,
          qty: 1,
        },
      })
    }
  }

  return (
    <section className="kit" aria-labelledby="kit-title">
      <h1 id="kit-title" className="script kit__title">
        Зберіть рюкзак до школи
      </h1>

      <div
        ref={ref}
        className="scene"
        role="group"
        tabIndex={0}
        aria-label="Набір на столі, повертається стрілками"
        {...handlers}
      >
        <div className="scene__stage" aria-hidden="true">
          {picked.map(({ slot, item }) => (
            <Place key={slot.key} slot={slot} item={item} />
          ))}
        </div>
      </div>

      <div className="kit__panel" ref={panel}>
        <p className="kit__hint">Потягніть аркуші, щоб повернути. Кожну річ можна замінити або прибрати.</p>
        <ul className="kit__list">
          {picked.map(({ slot, item }) => (
            <li key={slot.key} data-slot={slot.key} className={`kit__row${item ? '' : ' kit__row--empty'}`}>
              {item ? (
                <>
                  <Link to={`/product/${item.slug}`} className="kit__name">
                    {item.name}
                  </Link>
                  <span className="kit__price">{formatPrice(item.offer.price)}</span>
                  <span className="kit__actions">
                    {slot.items.length > 1 && (
                      <button type="button" aria-label={`Замінити: ${slot.name}`} onClick={() => put(slot.key, next(slot, choice))}>
                        Замінити
                      </button>
                    )}
                    <button type="button" aria-label={`Прибрати: ${slot.name}`} onClick={() => {
                        focusOn.current = `[data-slot=${slot.key}] .kit__add`
                        put(slot.key, null)
                      }}>
                      Прибрати
                    </button>
                  </span>
                </>
              ) : (
                <button type="button" className="kit__add" onClick={() => {
                    focusOn.current = `[data-slot=${slot.key}] .kit__actions button:last-child`
                    put(slot.key, slot.items[0].id)
                  }}>
                  {slot.add}
                </button>
              )}
            </li>
          ))}
        </ul>
        {kit.length > 0 && missing.length === 0 ? (
          <Link to="/cart" className="btn kit__buy kit__buy--done">
            Набір у кошику <span>Оформити</span>
          </Link>
        ) : (
          <button type="button" className="btn btn-buy kit__buy" disabled={kit.length === 0} onClick={buy}>
            {kit.length === 0 ? (
              'Додайте хоча б один предмет'
            ) : (
              <>
                Покласти набір у кошик <strong>{formatPrice(total)}</strong>
              </>
            )}
          </button>
        )}
        <p className="visually-hidden" role="status">
          {`У наборі: ${kit.map((i) => i.name).join(', ') || 'порожньо'}. Разом ${formatPrice(total)}`}
        </p>
      </div>
    </section>
  )
}

/** Те саме місце на сторінці, поки товари вантажаться: нічого не стрибає. */
export function KitSkeleton() {
  return (
    <section className="kit" aria-busy="true" aria-label="Завантаження">
      <h1 className="script kit__title">Зберіть рюкзак до школи</h1>
      <div className="scene">
        <div className="scene__stage" aria-hidden="true">
          {[['backpack', 'riukzaky'], ['pencil', 'penaly'], ['bottle', 'pliashky'], ['lunch', 'lanchboksy'], ['stationery', 'kantseliariia']].map(
            ([key, tint]) => (
              <span key={key} className={`sheet sheet--${key}`}>
                <span className={`paper tint-${tint}`} />
              </span>
            ),
          )}
        </div>
      </div>
      <div className="kit__panel" />
    </section>
  )
}
