import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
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
          <span>Попередня річ</span>
        </button>
        <button type="button" onClick={() => onNext(1)}>
          <span>Наступна річ</span>
        </button>
      </div>
    </>
  )
}

function Room({ goods, onFail, aside }: { goods: Map<string, ProductListItem>; onFail: () => void; aside: ReactNode }) {
  const host = useRef<HTMLDivElement>(null)
  const card = useRef<HTMLDivElement>(null)
  const scene = useRef<RoomScene | null>(null)
  const tags = useRef(new Map<string, HTMLElement>())
  const [ready, setReady] = useState(false)
  const [loaded, setLoaded] = useState(0)
  const [stop, setStop] = useState(0)
  const [flying, setFlying] = useState(false)
  const [touched, setTouched] = useState(false)
  const [held, setHeld] = useState<string | null>(null)
  const [can, setCan] = useState({ in: true, out: false, near: false })

  const stopNow = useRef(0) // зону могли обрати ще до того, як кімната відчинилася
  const walk = useCallback((i: number) => {
    stopNow.current = i
    setHeld(null)
    setTouched(true)
    setStop(i)
    scene.current?.goTo(i)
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
        onPick: (name, near) => (near ? setHeld(name) : walk(ZONES.findIndex((z) => z.things.includes(name)))),
        onFly: (now) => !closed && setFlying(now),
        onZoom: (now) => !closed && setCan(now),
        onOut: () => walk(0),
        onDrop: () => !closed && setHeld(null),
        onLost: () => !closed && onFail(),
        fullModel: demoModel,
      })
      if (closed) return opened.dispose()
      scene.current = opened
      opened.goTo(stopNow.current)
      setReady(true)
    }
    open().catch(() => !closed && onFail())
    return () => {
      closed = true
      scene.current?.dispose()
      scene.current = null
    }
  }, [goods, onFail, walk])

  // Річ у руках стоїть там, де вільно: на телефоні над карткою, на комп'ютері — ліворуч від неї.
  // Кнопка розділу довантажується пізніше, тож картка ще підростає.
  useEffect(() => {
    const over = card.current
    const measure = () => {
      const stage = host.current?.parentElement
      if (!held || !stage || !over) return scene.current?.focus(held, 0, 0)
      const wide = over.offsetWidth >= stage.offsetWidth * 0.8
      const under = Math.max(0, stage.offsetTop + stage.offsetHeight - over.offsetTop)
      const beside = Math.max(0, stage.offsetLeft + stage.offsetWidth - over.offsetLeft)
      scene.current?.focus(held, wide ? under : 0, wide ? 0 : beside)
    }
    measure()
    if (!over || !window.ResizeObserver) return
    const watch = new ResizeObserver(measure)
    watch.observe(over)
    return () => watch.disconnect()
  }, [held, ready])

  // Поклали річ — клавіатура знову на її ярличку.
  const lastHeld = useRef<string | null>(null)
  useEffect(() => {
    if (!held && lastHeld.current) tags.current.get(lastHeld.current)?.focus({ preventScroll: true })
    lastHeld.current = held
  }, [held])

  // З'явилися інші ярлички — сцена має поставити їх на місця.
  useEffect(() => scene.current?.refresh(), [ready, stop, held, flying, can.near])

  const step = (by: number) => {
    const list = ORDER.filter((name) => goods.has(name) || SOON[name])
    setHeld(list[(list.indexOf(held!) + by + list.length) % list.length])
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
    if (held) Object.assign(act, { Escape: () => setHeld(null), ArrowUp: () => scene.current?.turn(0, -TURN), ArrowDown: () => scene.current?.turn(0, TURN) })
    const press = (e: KeyboardEvent) => {
      if (!act[e.key] || e.ctrlKey || e.metaKey || e.altKey || (e.target as Element).closest?.('input, select, textarea')) return
      e.preventDefault()
      act[e.key]()
    }
    window.addEventListener('keydown', press)
    return () => window.removeEventListener('keydown', press)
  }, [held])

  const item = held ? goods.get(held) : undefined
  const title = item?.name ?? (held ? SOON[held].title : '')
  const tag = (name: string) => (el: HTMLElement | null) => {
    if (el) tags.current.set(name, el)
    else tags.current.delete(name)
  }
  const calm = ready && !held && !flying
  return (
    <>
      <nav className="room__stops" aria-label="Зони кімнати">
        {ZONES.map((z, i) => (
          <button key={z.title} type="button" aria-current={i === stop} onClick={() => walk(i)}>
            {z.title}
          </button>
        ))}
      </nav>
      <div className="room__tools">
        <div className="room__zoom">
          <button type="button" aria-label="Віддалити" disabled={!can.out} onClick={() => scene.current?.zoom(-1)}>
            −
          </button>
          <button type="button" aria-label="Наблизити" disabled={!can.in} onClick={() => scene.current?.zoom(1)}>
            +
          </button>
        </div>
        {aside}
      </div>
      <div className={`room__stage${ready ? ' is-ready' : ''}${held ? ' is-held' : ''}`} onPointerDown={() => setTouched(true)}>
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
            const on = calm && stop === 0 && !can.near
            return (
              <button key={z.title} type="button" ref={tag(`zone-${i}`)} className={`room__tag room__tag--spot${on ? ' is-on' : ''}`} style={{ visibility: on ? 'visible' : 'hidden' }} aria-label={`Підійти: ${z.title}`} onClick={() => walk(i)}>
                <span>{z.title}</span>
              </button>
            )
          })}
          {ZONES.map((z, i) =>
            z.things.map((name) => {
              const p = goods.get(name)
              const on = calm && i === stop
              if (!p && !SOON[name]) return null
              return (
                <button
                  key={name}
                  type="button"
                  ref={tag(name)}
                  className={`room__tag${p ? '' : ' room__tag--soon'}${on ? ' is-on' : ''}`}
                  style={{ visibility: on ? 'visible' : 'hidden' }}
                  aria-label={`Роздивитися: ${p ? `${p.name}, ${formatPrice(p.price)}` : `${SOON[name].title}, скоро в продажу`}`}
                  onClick={() => setHeld(name)}
                >
                  <span>{p ? formatPrice(p.price) : 'Скоро'}</span>
                </button>
              )
            }),
          )}
        </div>
        {ready && !touched && <p className="room__tip">Рухайте кімнату й торкайтеся речей</p>}
      </div>
      {held && (
        <div ref={card} className="room__card" role="dialog" aria-label={title}>
          <Held name={held} p={item} onClose={() => setHeld(null)} onNext={step} />
        </div>
      )}
    </>
  )
}

/** Лише тестовий сайт: дитяча кімната з партою, де лежить усе зі списку до школи. */
export default function RoomPage() {
  useTitle('Кімната школяра')
  const { data, error, reload } = useApi<ProductPage>('/api/products?page_size=60')
  const [list, setList] = useState(slowNetwork)
  const [failed, setFailed] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const goods = useMemo(() => {
    const all = new Map(data?.items.map((p) => [p.slug, p]))
    return new Map(ORDER.flatMap((s) => (all.has(s) ? [[s, all.get(s)!] as const] : [])))
  }, [data])
  const fail = useCallback(() => {
    setFailed(true)
    setList(true)
  }, [])

  // Кімната займає рівно те, що лишилося на екрані під шапкою.
  useLayoutEffect(() => {
    const fit = () => box.current?.style.setProperty('--top', `${Math.round(box.current.getBoundingClientRect().top + window.scrollY)}px`)
    fit()
    document.fonts?.ready.then(fit, () => undefined)
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  }, [list])

  const change = (
    <button type="button" className="room__switch" aria-label={list ? 'Показати кімнату' : 'Показати списком'} onClick={() => (setFailed(false), setList(!list))}>
      <span className="room__long">Показати </span>
      <span>{list ? 'кімнату' : 'списком'}</span>
    </button>
  )
  return (
    <div ref={box} className={`room${list ? ' room--list' : ''}`}>
      <div className="room__title">
        <h1>Кімната школяра</h1>
        {!list && <p>Тягніть кімнату, наближайте й торкайтеся речей</p>}
      </div>
      {error ? (
        <LoadError onRetry={reload} />
      ) : list ? (
        <>
          {change}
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
        <Room goods={goods} onFail={fail} aside={change} />
      ) : (
        <div className="room__stage">
          <Poster />
        </div>
      )}
    </div>
  )
}
