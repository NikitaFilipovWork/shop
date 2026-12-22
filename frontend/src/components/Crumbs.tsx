import { Fragment } from 'react'
import { Link } from 'react-router-dom'

/** Навігаційний ланцюжок: Головна / Канцелярія / Ручки гелеві. */
export function Crumbs({ path, current }: { path: { name: string; slug: string }[]; current: string }) {
  return (
    <nav aria-label="Навігаційний ланцюжок" className="crumbs">
      <Link to="/">Головна</Link>
      {path.map((c) => (
        <Fragment key={c.slug}>
          {' / '}
          <Link to={`/catalog/${c.slug}`}>{c.name}</Link>
        </Fragment>
      ))}
      {' / '}
      <span aria-current="page">{current}</span>
    </nav>
  )
}
