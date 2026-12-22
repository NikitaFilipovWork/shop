import { useId, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useApi, useCategories, type ProductPage } from '../api'
import { useCart } from '../cart/CartContext'
import { SHOP } from '../config'
import { PaymentMarks } from './PaymentMarks'
import { formatPrice } from '../lib/format'
import { loadMyOrders } from '../lib/myOrders'
import { useScrollMemory } from '../lib/scroll'
import { useDebounced } from '../lib/useDebounced'
import { CartIcon, SearchIcon } from './icons'

function SearchForm() {
  const [params] = useSearchParams()
  const { pathname } = useLocation()
  const current = pathname.startsWith('/catalog') ? (params.get('q') ?? '') : ''
  const [q, setQ] = useState(current)
  // Поле показує запит з адреси: інший пошук, перехід у категорію чи «назад» оновлюють його.
  const [shown, setShown] = useState(current)
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  if (shown !== current) {
    setShown(current)
    setQ(current)
    setOpen(false)
  }
  const navigate = useNavigate()
  const listId = useId()

  // Підказки як у великих магазинах: товари з фото й ціною вже під час введення.
  const query = useDebounced(q.trim(), 250)
  const { data } = useApi<ProductPage>(
    open && query.length >= 2 ? `/api/products?${new URLSearchParams({ q: query, page_size: '6' })}` : null,
  )
  const suggestions = open && query.length >= 2 ? (data?.items ?? []) : []

  const close = () => {
    setOpen(false)
    setActive(-1)
  }
  const goTo = (slug: string) => {
    close()
    navigate(`/product/${slug}`)
  }
  const searchAll = () => {
    close()
    const text = q.trim()
    navigate(text ? `/catalog?${new URLSearchParams({ q: text })}` : '/catalog')
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (active >= 0 && suggestions[active]) goTo(suggestions[active].slug)
    else searchAll()
  }
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Escape') return close()
    if (!suggestions.length) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => (a + 1) % suggestions.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => (a <= 0 ? suggestions.length - 1 : a - 1))
    }
  }

  return (
    <form className="search" role="search" onSubmit={submit}>
      <input
        type="search"
        aria-label="Пошук товарів"
        placeholder="Що шукаєте? Наприклад: пенал для дівчинки"
        value={q}
        autoComplete="off"
        aria-controls={suggestions.length > 0 ? listId : undefined}
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        onChange={(e) => {
          setQ(e.target.value)
          setOpen(true)
          setActive(-1)
        }}
        onKeyDown={onKeyDown}
        onBlur={() => setTimeout(close, 150)}
      />
      <button type="submit" aria-label="Знайти">
        <SearchIcon />
      </button>
      {suggestions.length > 0 && (
        <ul id={listId} role="listbox" aria-label="Підказки" className="search__suggest">
          {suggestions.map((p, i) => (
            <li
              key={p.id}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? 'is-active' : undefined}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => goTo(p.slug)}
            >
              <span className="search__thumb">{p.image ? <img src={p.image} alt="" /> : null}</span>
              <span className="search__name">{p.name}</span>
              <strong className="search__price">{formatPrice(p.price)}</strong>
            </li>
          ))}
          <li role="option" aria-selected={false} className="search__all" onMouseDown={(e) => e.preventDefault()} onClick={searchAll}>
            Усі результати для «{q.trim()}» →
          </li>
        </ul>
      )}
    </form>
  )
}

export function Layout() {
  const { count } = useCart()
  const { data: categories } = useCategories()
  useLocation() // перемальовуємо шапку при переході: після замовлення з'являється «Мої замовлення»
  const hasOrders = loadMyOrders().length > 0
  useScrollMemory()

  return (
    <div className="page">
      <a href="#main" className="skip-link">
        Перейти до вмісту
      </a>
      <header className="header">
        <div className="container header__row">
          <Link to="/" className="logo">
            <span className="logo__dot" />
            {SHOP.name}
          </Link>
          <SearchForm />
          <div className="header__contacts">
            <a href={SHOP.phoneHref}>{SHOP.phone}</a>
            {SHOP.hours}
          </div>
          {hasOrders && (
            <Link to="/orders" className="header__orders">
              Мої замовлення
            </Link>
          )}
          <Link to="/cart" className="header__cart">
            <CartIcon />
            Кошик · {count}
          </Link>
        </div>
        <nav aria-label="Категорії" className="header__nav">
          <div className="container header__nav-row">
            {(categories ?? []).map((c) => (
              <NavLink key={c.id} to={`/catalog/${c.slug}`}>
                {c.name}
              </NavLink>
            ))}
          </div>
        </nav>
      </header>
      <main id="main" className="container main">
        <Outlet />
      </main>
      <footer className="footer">
        <nav aria-label="Інформація" className="container footer__links">
          <Link to="/delivery">Доставка і оплата</Link>
          <Link to="/returns">Обмін і повернення</Link>
          <Link to="/contacts">Контакти</Link>
          <Link to="/offer">Публічна оферта</Link>
          <Link to="/privacy">Політика конфіденційності</Link>
          {hasOrders && <Link to="/orders">Мої замовлення</Link>}
        </nav>
        <div className="container footer__row">
          <PaymentMarks />
        </div>
        <div className="container footer__row">
          <span>© {new Date().getFullYear()} {SHOP.name}</span>
          <span>
            {SHOP.phone} · {SHOP.hours}
          </span>
        </div>
      </footer>
    </div>
  )
}
