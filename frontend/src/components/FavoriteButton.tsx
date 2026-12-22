import { useFavorites } from '../favorites/FavoritesContext'
import { HeartIcon } from './icons'

export function FavoriteButton({ id, name, className = '' }: { id: number; name: string; className?: string }) {
  const { ids, toggle } = useFavorites()
  const on = ids.includes(id)
  return (
    <button
      type="button"
      className={`fav${on ? ' fav--on' : ''} ${className}`}
      aria-pressed={on}
      aria-label={`${on ? 'Прибрати з обраного' : 'Додати в обране'}: ${name}`}
      onClick={() => toggle(id)}
    >
      <HeartIcon size={20} filled={on} />
    </button>
  )
}
