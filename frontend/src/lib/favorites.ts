/** «Обране»: id товарів у браузері (нові — першими), реєстрація не потрібна. */
export const FAVORITES_KEY = 'favorites'
export const MAX_FAVORITES = 60 // стільки товарів віддає магазин за один запит

export function loadFavorites(): number[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(FAVORITES_KEY) ?? '[]')
    return Array.isArray(data) ? data.filter((x): x is number => Number.isInteger(x)).slice(0, MAX_FAVORITES) : []
  } catch {
    return []
  }
}

export function saveFavorites(ids: number[]): void {
  try {
    localStorage.setItem(FAVORITES_KEY, JSON.stringify(ids))
  } catch {
    // приватний режим — живе, поки відкрита вкладка
  }
}
