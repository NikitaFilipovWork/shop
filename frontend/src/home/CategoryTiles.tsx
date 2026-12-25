import { Link } from 'react-router-dom'
import type { Showcase } from '../api'
import { ProductGlyph } from '../components/icons'
import { Paper } from '../components/Paper'
import { pluralUk } from '../lib/format'

/** Плитки розділів. Перша велика; кілька наступних — широкі, щоб в останньому ряду не лишалось дірок. */
export function CategoryTiles({ categories }: { categories: Showcase['categories'] }) {
  if (categories.length === 0) return null
  const wide = (4 - ((categories.length + 3) % 4)) % 4 // ряд із 4 клітинок, перша плитка займає 2×2
  const wideOnPhone = (categories.length + 1) % 2 // ряд із 2 клітинок, перша — на весь ряд
  return (
    <section aria-labelledby="tiles-title">
      <h2 id="tiles-title" className="visually-hidden">
        Розділи магазину
      </h2>
      <div className="tiles">
        {categories.map((c, i) => {
          // Не те саме фото, що вже лежить у наборі нагорі.
          const photo = (c.items[1] ?? c.items[0])?.offer
          const big = i === 0
          const size = [
            big && 'tile--big',
            i > 0 && i <= wide && 'tile--wide',
            i === categories.length - 1 && !big && wideOnPhone && 'tile--phone-wide',
          ]
          return (
            <Link key={c.slug} to={`/catalog/${c.slug}`} className={['tile', ...size].filter(Boolean).join(' ')}>
              {photo ? (
                <Paper
                  category={c.slug}
                  src={photo.image}
                  srcSet={big && photo.photo !== photo.image ? `${photo.image} 480w, ${photo.photo} 1600w` : undefined}
                  sizes={big ? '(max-width: 899px) 240px, 480px' : undefined}
                  loading="lazy"
                />
              ) : (
                <span className={`paper tint-${c.slug}`}>
                  <ProductGlyph category={c.slug} />
                </span>
              )}
              <span className="tile__name">{c.name}</span>{' '}
              <span className="tile__count">
                {c.count} {pluralUk(c.count, ['товар', 'товари', 'товарів'])}
              </span>
            </Link>
          )
        })}
      </div>
    </section>
  )
}
