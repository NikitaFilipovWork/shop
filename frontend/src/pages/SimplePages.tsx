import { Link } from 'react-router-dom'
import { useTitle } from '../lib/useTitle'

export function NotFoundPage() {
  useTitle('Сторінку не знайдено')
  return (
    <div className="panel empty">
      <h1>Сторінку не знайдено</h1>
      <Link to="/" className="link-strong">
        На головну →
      </Link>
    </div>
  )
}
