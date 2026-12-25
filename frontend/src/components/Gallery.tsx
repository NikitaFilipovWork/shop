import { useEffect, useRef, useState, type PointerEvent, type ReactNode } from 'react'
import { ChevronIcon, ProductGlyph } from './icons'
import { ModelViewer } from './ModelViewer'
import { Spin, useFrames } from './Spin'

type Image = { url: string; thumb?: string | null; variant_id: number | null }
type Connection = { saveData?: boolean; effectiveType?: string }

const NONE: string[] = []
const TILT = 10 // градусів від краю до краю: фото лише ледь нахиляється
const GRID = 6 // стільки менших фото на комп'ютері видно одразу під великим

/** Модель і кадри важчі за фото: на повільному чи дорогому інтернеті самі не відкриваються. */
const slowNetwork = () => {
  const c = (navigator as { connection?: Connection }).connection
  return c?.saveData === true || /2g|3g/.test(c?.effectiveType ?? '')
}

const tilt = (e: PointerEvent<HTMLDivElement>, on: boolean) => {
  if (on && e.pointerType !== 'mouse') return
  const box = e.currentTarget.getBoundingClientRect()
  const part = (at: number, size: number) => (on ? Math.round((at / size - 0.5) * TILT * 10) / 10 : 0)
  e.currentTarget.style.setProperty('--tilt-y', `${part(e.clientX - box.left, box.width)}deg`)
  e.currentTarget.style.setProperty('--tilt-x', `${-part(e.clientY - box.top, box.height)}deg`)
}

/** Галерея товару: першим великим — те, що можна крутити (3D-модель, кадри 360°), далі фото.
 *  Комп'ютер: плитка по дві в ряд. Телефон: стрічка, яку гортають пальцем, стрілками чи крапками.
 *  activeVariant — обраний колір: його фото стає першим серед фото. */
export function Gallery({
  images,
  spin = NONE,
  model = null,
  alt,
  activeVariant,
  category,
  badge,
}: {
  images: Image[]
  spin?: string[]
  model?: string | null
  alt: string
  activeVariant: number
  category: string | null
  badge?: ReactNode
}) {
  const own = images.filter((i) => i.variant_id === activeVariant)
  const photos = own.length > 0 ? [...own, ...images.filter((i) => i.variant_id !== activeVariant)] : images
  const poster = photos[0]?.url ?? spin[0]
  const [slow] = useState(slowNetwork)
  // Решта кадрів вантажиться після першої картинки, щоб не гальмувати сторінку.
  const [ready, setReady] = useState(false)
  const [wanted, setWanted] = useState(!slow)
  const frames = useFrames(spin, ready && wanted)
  const [all, setAll] = useState(false)

  const items: { key: string; label: string; short?: string; body: ReactNode }[] = []
  if (model) items.push({ key: model, label: '3D-модель', short: '3D', body: <ModelViewer key={model} url={model} alt={alt} poster={poster} auto={!slow} /> })
  if (spin.length > 0) {
    const body = (
      <div className="gallery__spin" onPointerDown={() => setWanted(true)} onKeyDown={() => setWanted(true)}>
        <Spin frames={spin} {...frames} alt={alt} onFirst={() => setReady(true)} />
      </div>
    )
    items.push({ key: 'spin', label: 'Покрутити 360°', short: '360°', body })
  }
  const turnable = items.length
  photos.forEach((img, i) =>
    items.push({
      key: img.url,
      label: `Фото ${i + 1} з ${photos.length}`,
      body: <img src={img.url} alt={i === 0 ? alt : `${alt}, фото ${i + 1}`} loading={items.length > 0 ? 'lazy' : undefined} />,
    }),
  )

  const strip = useRef<HTMLDivElement>(null)
  const [index, setIndex] = useState(0)
  const go = (i: number) => {
    setIndex(i)
    const el = strip.current
    el?.scrollTo?.({ left: i * el.clientWidth, behavior: !matchMedia('(prefers-reduced-motion: reduce)').matches ? 'smooth' : 'instant' })
  }
  // Модель додалася вже після фото — вона перша, тож показуємо її, а не місце, де зупинилася стрічка.
  useEffect(() => {
    if (turnable > 0) strip.current?.scrollTo?.({ left: 0, behavior: 'instant' })
  }, [turnable])
  // Обрали колір — на телефоні стрічка повертається до його фото.
  const shown = useRef(activeVariant)
  const first = own.length > 0 ? turnable : null
  useEffect(() => {
    if (shown.current === activeVariant) return
    shown.current = activeVariant
    const el = strip.current
    if (first !== null) el?.scrollTo?.({ left: first * el.clientWidth, behavior: 'instant' }) // onScroll оновить крапки
  }, [activeVariant, first])

  if (items.length === 0) {
    return (
      <div className={`product__media tint-${category ?? 'other'}`}>
        <ProductGlyph category={category} size={180} />
        {badge}
      </div>
    )
  }
  const rest = !all && items.length > GRID + 2 // заради одного фото кнопку не показуємо
  const canTilt = turnable === 0

  return (
    <div className="gallery">
      <div className="gallery__frame">
        <div
          ref={strip}
          className="gallery__strip"
          onScroll={(e) => {
            const { scrollLeft, clientWidth } = e.currentTarget
            if (clientWidth) setIndex(Math.min(items.length - 1, Math.round(scrollLeft / clientWidth)))
          }}
        >
          {items.map((item, i) => (
            <div
              key={item.key}
              className={`gallery__item${rest && i > GRID ? ' gallery__item--more' : ''}`}
              onPointerMove={canTilt ? (e) => tilt(e, true) : undefined}
              onPointerLeave={canTilt ? (e) => tilt(e, false) : undefined}
            >
              {item.body}
              {i === 0 && badge}
            </div>
          ))}
        </div>
        {index > 0 && (
          <button type="button" className="gallery__arrow gallery__arrow--prev" aria-label="Попереднє фото" onClick={() => go(index - 1)}>
            <ChevronIcon dir="left" />
          </button>
        )}
        {index < items.length - 1 && (
          <button type="button" className="gallery__arrow gallery__arrow--next" aria-label="Наступне фото" onClick={() => go(index + 1)}>
            <ChevronIcon />
          </button>
        )}
      </div>
      {items.length > 1 && (
        <div className="gallery__dots">
          {items.map((item, i) => (
            <button
              key={item.key}
              type="button"
              className={item.short ? 'gallery__dot gallery__dot--turn' : 'gallery__dot'}
              aria-label={item.label}
              aria-current={i === index}
              onClick={() => go(i)}
            >
              <span aria-hidden="true">{item.short}</span>
            </button>
          ))}
        </div>
      )}
      {rest && (
        <button type="button" className="btn gallery__all" onClick={() => setAll(true)}>
          Усі фото ({photos.length})
        </button>
      )}
    </div>
  )
}
