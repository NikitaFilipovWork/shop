/** «Ви переглядали»: id товарів, які покупець відкривав (нові — першими), у localStorage. */
const KEY = 'viewed'
const MAX = 12

export function loadViewed(): number[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(data) ? data.filter((x): x is number => Number.isInteger(x)) : []
  } catch {
    return []
  }
}

export function rememberViewed(id: number): void {
  try {
    localStorage.setItem(KEY, JSON.stringify([id, ...loadViewed().filter((x) => x !== id)].slice(0, MAX)))
  } catch {
    // приватний режим — не запам'ятовуємо
  }
}
