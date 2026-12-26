import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi, useCategories, type Category, type ProductListItem, type ProductPage } from '../../api'
import { LoadError } from '../../components/LoadError'
import { Price } from '../../components/Price'
import { CardBuy, ProductGrid } from '../../components/ProductCard'
import { StockLabel } from '../../components/StockLabel'
import { formatPrice, pluralUk } from '../../lib/format'
import { slowNetwork } from '../../lib/network'
import { useTitle } from '../../lib/useTitle'
import { demoModel } from '../models'
import posterTall from './poster-tall.webp'
import poster from './poster.webp'
import './room.css'
import type { RoomScene } from './roomScene'
import { allOf, sectionFor, SOON } from './things'
import { ZONES } from './view'

const TURN = Math.PI / 12
const LET_GO = 90 // стільки пікселів прокрутки — і річ повертається на місце
const ORDER = ZONES.flatMap((z) => z.things)
const SPOTS = Object.fromEntries(ZONES.flatMap((z, i) => (z.spot ? [[`zone-${i}`, z.spot]] : [])))

/** Кадр кімнати, поки вантажиться справжня: для телефона — високий. */
const Poster = () => (
  <picture>
    <source media="(max-aspect-ratio: 3/4)" srcSet={posterTall} />
    <img className="room__poster" src={poster} alt="" />
  </picture>
)

/** Перехід до всіх таких товарів: «Усі рюкзаки, 7 товарів від 2 100 ₴». */
function AllLikeThis({ section }: { section: Category }) {
  const { data } = useApi<ProductPage>(`/api/products?category=${section.slug}&sort=price_asc&page_size=1`)
  const cheapest = data?.items[0]
  return (
    <Link to={`/catalog/${section.slug}`} className="room__all">
      <strong>{allOf(section.name)}</strong>
      {data && cheapest && (
        <span>
          {data.total} {pluralUk(data.total, ['товар', 'товари', 'товарів'])} від {formatPrice(cheapest.price)}
        </span>
      )}
    </Link>
  )
}

function Held({ name, p, onClose, onNext }: { name: string; p?: ProductListItem; onClose: () => void; onNext: (step: number) => void }) {
  const close = useRef<HTMLButtonElement>(null)
  useEffect(() => close.current?.focus({ preventScroll: true }), [name])
  const { data: categories } = useCategories()
  const section = p ? categories?.find((c) => c.slug === p.category_slug) : sectionFor(SOON[name], categories)
  const url = `/product/${p?.slug}`
  return (
    <>
      <button ref={close} type="button" className="room__close" aria-label="Покласти на місце" onClick={onClose}>
        ×
      </button>
      <h2>{p?.name ?? SOON[name].title}</h2>
      {p && (
        <>
          <Price price={p.price} oldPrice={p.old_price} from={p.price_from} large />
          <StockLabel stock={p.stock} />
          <CardBuy p={p} url={url} wide />
          <Link to={url} className="room__more">
            Усе про товар
          </Link>
        </>
      )}
      {section ? <AllLikeThis key={section.slug} section={section} /> : !p && categories && <p className="room__soon">Скоро в продажу</p>}
      <div className="room__steps">
        <button type="button" onClick={() => onNext(-1)}>
          Попередня річ
        </button>
        <button type="button" onClick={() => onNext(1)}>
          Наступна річ
        </button>
      </div>
    </>
  )
}

function Room({ goods, onFail, onStop }: { goods: Map<string, ProductListItem>; onFail: () => void; onStop: (stop: number) => void }) {
  const track = useRef<HTMLDivElement>(null)
  const host = useRef<HTMLDivElement>(null)
  const stops = useRef<HTMLElement>(null)
  const scene = useRef<RoomScene | null>(null)
  const tags = useRef(new Map<string, HTMLElement>())
  const takenAt = useRef(0)
  const progress = useRef(0)
  const [ready, setReady] = useState(false)
  const [loaded, setLoaded] = useState(0)
  const [stop, setStop] = useState(0)
  const [held, setHeld] = useState<string | null>(null)
  const [can, setCan] = useState({ in: true, out: false, near: false })
  const heldNow = useRef(held)
  const walkTo = useRef<(i: number) => void>(() => undefined)

  const take = useCallback((slug: string | null) => {
    heldNow.current = slug
    takenAt.current = window.scrollY
    setHeld(slug)
    scene.current?.focus(slug)
  }, [])

  useEffect(() => {
    let closed = false
    const open = async () => {
      const { openRoom } = await import('./roomScene')
      if (closed || !host.current) return
      const opened = await openRoom(host.current, {
        things: ORDER.filter((name) => goods.has(name) || SOON[name]),
        tags: tags.current,
        spots: SPOTS,
        onProgress: (part) => !closed && setLoaded(part),
        onPick: take,
        onZoom: (now) => !closed && setCan(now),
        onOut: () => walkTo.current(0),
        onLost: () => !closed && onFail(),
        fullModel: demoModel,
      })
      if (closed) return opened.dispose()
      scene.current = opened
      opened.goTo(progress.current)
      setReady(true)
    }
    open().catch(() => !closed && onFail())
    return () => {
      closed = true
      scene.current?.dispose()
      scene.current = null
    }
  }, [goods, onFail, take])

  // Камера їде за прокруткою сторінки: працюють колесо, палець, клавіатура й смуга прокрутки.
  useEffect(() => {
    const follow = () => {
      const el = track.current
      if (!el) return
      const way = el.offsetHeight - innerHeight
      const p = way > 0 ? (Math.min(way, Math.max(0, -el.getBoundingClientRect().top)) / way) * (ZONES.length - 1) : 0
      progress.current = p
      scene.current?.goTo(p)
      setStop(Math.round(p))
      // Поки видно шапку сайту, низ кімнати за краєм вікна: меню піднімаємо, щоб його було видно.
      el.style.setProperty('--cut', `${Math.max(0, Math.round(el.getBoundingClientRect().top))}px`)
      if (heldNow.current && Math.abs(window.scrollY - takenAt.current) > LET_GO) take(null)
    }
    follow()
    window.addEventListener('scroll', follow, { passive: true })
    window.addEventListener('resize', follow)
    return () => {
      window.removeEventListener('scroll', follow)
      window.removeEventListener('resize', follow)
    }
  }, [take])

  // Поклали річ — клавіатура знову на її ярличку.
  const lastHeld = useRef<string | null>(null)
  useEffect(() => {
    if (!held && lastHeld.current) tags.current.get(lastHeld.current)?.focus({ preventScroll: true })
    lastHeld.current = held
  }, [held])

  // З'явилися інші ярлички — сцена має поставити їх на місця.
  useEffect(() => scene.current?.goTo(progress.current), [ready, stop, held])

  useEffect(() => {
    onStop(stop)
    const menu = stops.current
    const now = menu?.children[stop] as HTMLElement | undefined
    if (menu && now) menu.scrollLeft = now.offsetLeft - (menu.clientWidth - now.offsetWidth) / 2
  }, [stop, onStop])

  const walk = useCallback((i: number) => {
    take(null)
    const el = track.current
    if (!el) return
    const top = window.scrollY + el.getBoundingClientRect().top + ((el.offsetHeight - innerHeight) * i) / (ZONES.length - 1)
    window.scrollTo({ top, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
  }, [take])
  useEffect(() => {
    walkTo.current = walk
  }, [walk])
  const step = (by: number) => {
    const list = ORDER.filter((name) => goods.has(name) || SOON[name])
    take(list[(list.indexOf(held!) + by + list.length) % list.length])
  }
  // На вікні, а не на картці: після «Купити» кнопка зникає, і фокус лишається ніде.
  useEffect(() => {
    const act: Record<string, () => void> = {
      '+': () => scene.current?.zoom(1),
      '=': () => scene.current?.zoom(1),
      '-': () => scene.current?.zoom(-1),
      ArrowRight: () => scene.current?.turn(TURN, 0),
      ArrowLeft: () => scene.current?.turn(-TURN, 0),
    }
    // Без речі в руках стрілки вгору й униз гортають сторінку, як завжди.
    if (held) Object.assign(act, { Escape: () => take(null), ArrowUp: () => scene.current?.turn(0, -TURN), ArrowDown: () => scene.current?.turn(0, TURN) })
    const press = (e: KeyboardEvent) => {
      if (!act[e.key] || e.ctrlKey || e.metaKey || e.altKey || (e.target as Element).closest?.('input, select, textarea')) return
      e.preventDefault()
      act[e.key]()
    }
    window.addEventListener('keydown', press)
    return () => window.removeEventListener('keydown', press)
  }, [held, take])

  const item = held ? goods.get(held) : undefined
  const title = item?.name ?? (held ? SOON[held].title : '')
  const tag = (name: string) => (el: HTMLElement | null) => {
    if (el) tags.current.set(name, el)
    else tags.current.delete(name)
  }
  return (
    <div ref={track} className="room__track" style={{ height: `${ZONES.length * 100}svh` }}>
      <div className={`room__stage${ready ? ' is-ready' : ''}${held ? ' is-held' : ''}`}>
        <Poster />
        <div ref={host} className="room__view" />
        {!ready && (
          <div className="room__loading" role="status">
            Відчиняємо кімнату…
            <progress max={1} value={loaded || undefined} aria-label="Завантаження кімнати" />
          </div>
        )}
        <div className="room__tags">
          {ZONES.map((z, i) => {
            if (!z.spot) return null
            const on = ready && stop === 0 && !held && !can.near
            return (
              <button key={z.title} type="button" ref={tag(`zone-${i}`)} className={`room__tag room__tag--spot${on ? ' is-on' : ''}`} style={on ? undefined : { visibility: 'hidden' }} aria-label={`Підійти: ${z.title}`} onClick={() => walk(i)}>
                <span>{z.title}</span>
              </button>
            )
          })}
          {ZONES.map((z, i) =>
            z.things.map((name) => {
              const p = goods.get(name)
              const on = ready && i === stop && !held
              if (!p && !SOON[name]) return null
              return (
                <button
                  key={name}
                  type="button"
                  ref={tag(name)}
                  className={`room__tag${p ? '' : ' room__tag--soon'}${on ? ' is-on' : ''}`}
                  style={on ? undefined : { visibility: 'hidden' }}
                  aria-label={`Роздивитися: ${p ? `${p.name}, ${formatPrice(p.price)}` : `${SOON[name].title}, скоро в продажу`}`}
                  onClick={() => take(name)}
                >
                  <span>{p ? formatPrice(p.price) : 'Скоро'}</span>
                </button>
              )
            }),
          )}
        </div>
        <nav ref={stops} className="room__stops" aria-label="Зупинки в кімнаті">
          {ZONES.map((z, i) => (
            <button key={z.title} type="button" aria-current={i === stop} onClick={() => walk(i)}>
              {z.title}
            </button>
          ))}
        </nav>
        <div className="room__zoom">
          <button type="button" aria-label="Наблизити" disabled={!can.in} onClick={() => scene.current?.zoom(1)}>
            +
          </button>
          <button type="button" aria-label="Віддалити" disabled={!can.out} onClick={() => scene.current?.zoom(-1)}>
            −
          </button>
        </div>
        {held && (
          <div className="room__card" role="dialog" aria-label={title}>
            <Held name={held} p={item} onClose={() => take(null)} onNext={step} />
          </div>
        )}
      </div>
    </div>
  )
}

/** Лише тестовий сайт: дитяча кімната з партою, де речі — справжні товари магазину. */
export default function RoomPage() {
  useTitle('Кімната школяра')
  const { data, error, reload } = useApi<ProductPage>('/api/products?page_size=60')
  const [list, setList] = useState(slowNetwork)
  const [failed, setFailed] = useState(false)
  const [stop, setStop] = useState(0)
  const goods = useMemo(() => {
    const all = new Map(data?.items.map((p) => [p.slug, p]))
    return new Map(ORDER.flatMap((s) => (all.has(s) ? [[s, all.get(s)!] as const] : [])))
  }, [data])
  const fail = useCallback(() => {
    setFailed(true)
    setList(true)
  }, [])

  return (
    <div className={`room${list ? ' room--list' : ''}${stop > 0 ? ' is-inside' : ''}`}>
      <div className="room__head">
        <div className="room__title">
          <h1>Кімната школяра</h1>
          {!list && <p>Гортайте, наближайте й торкайтеся речей</p>}
        </div>
        <button type="button" className="room__switch" aria-label={list ? 'Показати кімнату' : 'Показати списком'} onClick={() => (setFailed(false), setList(!list))}>
          <span className="room__long">Показати </span>
          <span>{list ? 'кімнату' : 'списком'}</span>
        </button>
      </div>
      {error ? (
        <LoadError onRetry={reload} />
      ) : list ? (
        <>
          {failed && <p role="status">Не вдалося показати кімнату на цьому пристрої, тому тут список речей.</p>}
          {data ? <ProductGrid items={[...goods.values()]} /> : <p className="muted">Завантаження…</p>}
          <section className="room__later" aria-labelledby="room-later">
            <h2 id="room-later">Скоро в продажу</h2>
            <ul>
              {Object.entries(SOON).map(([name, soon]) => (
                <li key={name}>{soon.title}</li>
              ))}
            </ul>
          </section>
        </>
      ) : data ? (
        <Room goods={goods} onFail={fail} onStop={setStop} />
      ) : (
        <div className="room__track">
          <div className="room__stage">
            <Poster />
          </div>
        </div>
      )}
    </div>
  )
}
