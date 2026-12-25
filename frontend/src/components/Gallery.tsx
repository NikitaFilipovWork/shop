import { useEffect, useRef, useState, type PointerEvent } from 'react'
import { ChevronIcon, ProductGlyph } from './icons'
import { ModelViewer } from './ModelViewer'
import { Spin, useFrames } from './Spin'

type Image = { url: string; thumb?: string | null; variant_id: number | null }

const NONE: string[] = []
const TILT = 10 // градусів від краю до краю: фото лише ледь нахиляється

/** Галерея як у великих магазинах: головне фото, стрілки, мініатюри, свайп на телефоні.
 *  activeVariant — обраний колір: якщо в нього є своє фото, показуємо його.
 *  Є кадри 360° чи 3D-модель — поверх фото кнопки, що їх відкривають. */
export function Gallery({
  images: photos,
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
  badge?: React.ReactNode
}) {
  const images = photos.length > 0 || spin.length === 0 ? photos : [{ url: spin[0], variant_id: null }]
  const variantIndex = images.findIndex((i) => i.variant_id === activeVariant)
  // Обраний колір «перемикає» галерею на своє фото; далі покупець гортає сам.
  const [state, setState] = useState({ variant: activeVariant, index: Math.max(variantIndex, 0) })
  let index = state.index
  if (state.variant !== activeVariant) {
    index = variantIndex >= 0 ? variantIndex : state.index
    setState({ variant: activeVariant, index })
  }
  const go = (i: number) => setState({ variant: activeVariant, index: (i + images.length) % images.length })
  const touchX = useRef<number | null>(null)

  const [view, setView] = useState<'photo' | 'spin' | 'model'>('photo')
  const [photoReady, setPhotoReady] = useState(false)
  // Кадри важчі за фото: тягнемо їх після першого фото, а в режимі економії трафіку — лише на прохання.
  const saving = (navigator as { connection?: { saveData?: boolean } }).connection?.saveData === true
  const frames = useFrames(spin, view === 'spin' || (photoReady && !saving))
  const back = useRef<HTMLButtonElement>(null)
  const openers = useRef({ spin: null as HTMLButtonElement | null, model: null as HTMLButtonElement | null })
  const opened = useRef<'spin' | 'model' | null>(null)
  // Натиснута кнопка зникає — фокус переходить на ту, що її змінила.
  useEffect(() => {
    if (view !== 'photo') {
      opened.current = view
      back.current?.focus()
    } else if (opened.current) {
      openers.current[opened.current]?.focus()
      opened.current = null
    }
  }, [view])

  const turnable = spin.length > 0 || Boolean(model)
  const tilt = (e: PointerEvent<HTMLDivElement>, on: boolean) => {
    if (turnable || (on && e.pointerType !== 'mouse')) return
    const box = e.currentTarget.getBoundingClientRect()
    const part = (at: number, size: number) => (on ? Math.round((at / size - 0.5) * TILT * 10) / 10 : 0)
    e.currentTarget.style.setProperty('--tilt-y', `${part(e.clientX - box.left, box.width)}deg`)
    e.currentTarget.style.setProperty('--tilt-x', `${-part(e.clientY - box.top, box.height)}deg`)
  }
  const buttons = turnable && (
    <div className="gallery__views">
      {view !== 'photo' && (
        <button type="button" ref={back} onClick={() => setView('photo')}>
          Назад до фото
        </button>
      )}
      {spin.length > 0 && view !== 'spin' && (
        <button type="button" ref={(el) => void (openers.current.spin = el)} onClick={() => setView('spin')}>
          Покрутити 360°
        </button>
      )}
      {model && view !== 'model' && (
        <button type="button" ref={(el) => void (openers.current.model = el)} onClick={() => setView('model')}>
          3D-модель
        </button>
      )}
    </div>
  )

  if (view !== 'photo') {
    return (
      <div className="gallery">
        <div className={`product__media gallery__main gallery__main--turn${view === 'model' ? ` tint-${category ?? 'other'}` : ''}`}>
          {view === 'spin' ? <Spin frames={spin} {...frames} alt={alt} /> : <ModelViewer url={model!} alt={alt} />}
        </div>
        {buttons}
      </div>
    )
  }
  if (images.length === 0) {
    return (
      <div className="gallery">
        <div className={`product__media tint-${category ?? 'other'}`}>
          <ProductGlyph category={category} size={180} />
          {badge}
        </div>
        {buttons}
      </div>
    )
  }

  const current = images[Math.min(index, images.length - 1)]
  const many = images.length > 1

  return (
    <div className="gallery">
      <div
        className="product__media gallery__main"
        onPointerMove={(e) => tilt(e, true)}
        onPointerLeave={(e) => tilt(e, false)}
        onTouchStart={(e) => (touchX.current = e.touches[0].clientX)}
        onTouchEnd={(e) => {
          if (touchX.current === null) return
          const dx = e.changedTouches[0].clientX - touchX.current
          touchX.current = null
          if (many && Math.abs(dx) > 40) go(index + (dx < 0 ? 1 : -1))
        }}
      >
        <img src={current.url} alt={alt} onLoad={() => setPhotoReady(true)} />
        {badge}
        {many && (
          <>
            <button type="button" className="gallery__arrow gallery__arrow--prev" aria-label="Попереднє фото" onClick={() => go(index - 1)}>
              <ChevronIcon dir="left" />
            </button>
            <button type="button" className="gallery__arrow gallery__arrow--next" aria-label="Наступне фото" onClick={() => go(index + 1)}>
              <ChevronIcon />
            </button>
            <span className="gallery__counter" aria-hidden="true">
              {index + 1} / {images.length}
            </span>
          </>
        )}
      </div>
      {buttons}
      {many && (
        <div className="gallery__thumbs">
          {images.map((img, i) => (
            <button
              key={img.url}
              type="button"
              className={`gallery__thumb${i === index ? ' gallery__thumb--active' : ''}`}
              aria-label={`Фото ${i + 1} з ${images.length}`}
              aria-pressed={i === index}
              onClick={() => go(i)}
            >
              <img src={img.thumb ?? img.url} alt="" loading="lazy" />
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
