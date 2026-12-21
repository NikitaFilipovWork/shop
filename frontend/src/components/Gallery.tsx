import { useRef, useState } from 'react'
import { ChevronIcon, ProductGlyph } from './icons'

type Image = { url: string; thumb?: string | null; variant_id: number | null }

/** Галерея як у великих магазинах: головне фото, стрілки, мініатюри, свайп на телефоні.
 *  activeVariant — обраний колір: якщо в нього є своє фото, показуємо його. */
export function Gallery({
  images,
  alt,
  activeVariant,
  category,
  badge,
}: {
  images: Image[]
  alt: string
  activeVariant: number
  category: string | null
  badge?: React.ReactNode
}) {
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

  if (images.length === 0) {
    return (
      <div className={`product__media tint-${category ?? 'other'}`}>
        <ProductGlyph category={category} size={180} />
        {badge}
      </div>
    )
  }

  const current = images[Math.min(index, images.length - 1)]
  const many = images.length > 1

  return (
    <div className="gallery">
      <div
        className="product__media gallery__main"
        onTouchStart={(e) => (touchX.current = e.touches[0].clientX)}
        onTouchEnd={(e) => {
          if (touchX.current === null) return
          const dx = e.changedTouches[0].clientX - touchX.current
          touchX.current = null
          if (many && Math.abs(dx) > 40) go(index + (dx < 0 ? 1 : -1))
        }}
      >
        <img src={current.url} alt={alt} />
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
