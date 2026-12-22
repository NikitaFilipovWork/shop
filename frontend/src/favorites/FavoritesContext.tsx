import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { FAVORITES_KEY, loadFavorites, MAX_FAVORITES, saveFavorites } from '../lib/favorites'

type Favorites = { ids: number[]; toggle: (id: number) => void; keepOnly: (ids: number[]) => void }

const FavoritesContext = createContext<Favorites | null>(null)

export function FavoritesProvider({ children }: { children: ReactNode }) {
  const [ids, setIds] = useState(loadFavorites)
  useEffect(() => {
    // Не переписуємо те саме: інакше дві вкладки відповідали б одна одній без кінця.
    if (JSON.stringify(loadFavorites()) !== JSON.stringify(ids)) saveFavorites(ids)
  }, [ids])
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === FAVORITES_KEY || e.key === null) setIds(loadFavorites())
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  const toggle = useCallback(
    (id: number) => setIds((s) => (s.includes(id) ? s.filter((x) => x !== id) : [id, ...s].slice(0, MAX_FAVORITES))),
    [],
  )
  const keepOnly = useCallback((keep: number[]) => setIds((s) => s.filter((id) => keep.includes(id))), [])
  const value = useMemo(() => ({ ids, toggle, keepOnly }), [ids, toggle, keepOnly])
  return <FavoritesContext.Provider value={value}>{children}</FavoritesContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useFavorites(): Favorites {
  const favorites = useContext(FavoritesContext)
  if (!favorites) throw new Error('useFavorites поза FavoritesProvider')
  return favorites
}
