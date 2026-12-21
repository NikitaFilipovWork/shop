import { useState, type FormEvent } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useCategories } from '../api'
import { useCart } from '../cart/CartContext'
import { SHOP } from '../config'
import { loadMyOrders } from '../lib/myOrders'
import { CartIcon, SearchIcon } from './icons'

function SearchForm() {
  const [params] = useSearchParams()
  const { pathname } = useLocation()
  const current = pathname.startsWith('/catalog') ? (params.get('q') ?? '') : ''
  const [q, setQ] = useState(current)
  // Поле показує запит з адреси: інший пошук, перехід у категорію чи «назад» оновлюють його.
  const [shown, setShown] = useState(current)
  if (shown !== current) {
    setShown(current)
    setQ(current)
  }
  const navigate = useNavigate()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const query = q.trim()
    navigate(query ? `/catalog?${new URLSearchParams({ q: query })}` : '/catalog')
  }

  return (
    <form className="search" role="search" onSubmit={submit}>
      <input
        type="search"
        aria-label="Пошук товарів"
        placeholder="Що шукаєте? Наприклад: пенал для дівчинки"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <button type="submit" aria-label="Знайти">
        <SearchIcon />
      </button>
    </form>
  )
}

export function Layout() {
  const { count } = useCart()
  const { data: categories } = useCategories()
  useLocation() // перемальовуємо шапку при переході: після замовлення з'являється «Мої замовлення»
  const hasOrders = loadMyOrders().length > 0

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
          <span>© {new Date().getFullYear()} {SHOP.name}</span>
          <span>
            {SHOP.phone} · {SHOP.hours}
          </span>
        </div>
      </footer>
    </div>
  )
}
