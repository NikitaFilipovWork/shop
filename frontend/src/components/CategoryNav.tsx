import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { useCategories } from '../api'
import { subCategories, topCategories } from '../lib/categories'
import { MenuIcon } from './icons'

const IN_ROW = 8

/** Рядок категорій: кнопка «Усі категорії» з повним меню й кілька великих розділів — завжди в один рядок. */
export function CategoryNav() {
  const { data, loading } = useCategories()
  const all = data ?? []
  const top = topCategories(all)
  const { key } = useLocation()
  // Меню відкрите лише для тієї сторінки, де його відкрили: перехід закриває його сам.
  const [openAt, setOpenAt] = useState<string | null>(null)
  const open = openAt === key
  const root = useRef<HTMLElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      setOpenAt(null)
      button.current?.focus()
    }
    const onPointer = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpenAt(null)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onPointer)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onPointer)
    }
  }, [open])

  // Місце під рядок є від початку, щоб сторінка не стрибала, коли категорії завантажаться.
  if (top.length === 0) return loading ? <div className="header__nav header__nav--loading" /> : null
  const close = () => setOpenAt(null)
  return (
    <nav aria-label="Категорії" className="header__nav" ref={root}>
      <div className="container header__nav-row">
        <button
          ref={button}
          type="button"
          className="header__menu"
          aria-expanded={open}
          aria-controls="all-categories"
          onClick={() => setOpenAt(open ? null : key)}
        >
          <MenuIcon size={18} />
          Усі категорії
        </button>
        <div className="header__nav-links">
          {top.slice(0, IN_ROW).map((c) => (
            <NavLink key={c.id} to={`/catalog/${c.slug}`}>
              {c.name}
            </NavLink>
          ))}
        </div>
      </div>
      {open && (
        <div id="all-categories" role="group" aria-label="Усі категорії" className="mega">
          <div className="container mega__grid">
            {top.map((c) => (
              <div key={c.id} className="mega__col">
                <Link to={`/catalog/${c.slug}`} className="mega__title" onClick={close}>
                  {c.name}
                </Link>
                {subCategories(all, c.id).map((s) => (
                  <Link key={s.id} to={`/catalog/${s.slug}`} onClick={close}>
                    {s.name}
                  </Link>
                ))}
              </div>
            ))}
          </div>
          <div className="container">
            <Link to="/catalog" className="mega__title" onClick={close}>
              Усі товари →
            </Link>
          </div>
        </div>
      )}
    </nav>
  )
}
