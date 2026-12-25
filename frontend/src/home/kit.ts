/** Набір «Зберіть рюкзак до школи»: з яких розділів беремо предмети й що обрав покупець. */
import type { Showcase, ShowcaseItem } from '../api'

type Source = { slug: string; name: string; add: string; match?: RegExp }
/** Для кожного місця — розділи за порядком: перший, де щось є. match — бо в розділі рюкзаків лежать і бананки. */
const PLACES: { key: string; from: Source[] }[] = [
  { key: 'backpack', from: [{ slug: 'riukzaky', name: 'Рюкзак', add: 'Додати рюкзак', match: /рюкзак|ранець/i }] },
  { key: 'pencil', from: [{ slug: 'penaly', name: 'Пенал', add: 'Додати пенал', match: /пенал/i }] },
  {
    key: 'bottle',
    from: [
      { slug: 'pliashky', name: 'Пляшка', add: 'Додати пляшку' },
      { slug: 'termosy', name: 'Термос', add: 'Додати термос' },
    ],
  },
  { key: 'lunch', from: [{ slug: 'lanchboksy', name: 'Ланчбокс', add: 'Додати ланчбокс' }] },
  { key: 'stationery', from: [{ slug: 'kantseliariia', name: 'Канцелярія', add: 'Додати канцелярію' }] },
]

export type Slot = { key: string; name: string; add: string; category: string; items: ShowcaseItem[] }

/** Місця набору, для яких є товари. Без рюкзака набору немає — порожній список. */
export function kitSlots(data: Showcase): Slot[] {
  const slots = PLACES.flatMap(({ key, from }): Slot[] => {
    for (const { slug, name, add, match } of from) {
      const all = data.categories.find((c) => c.slug === slug)?.items ?? []
      const items = match ? all.filter((i) => match.test(i.name)) : all
      if (items.length > 0) return [{ key, name, add, category: slug, items }]
    }
    return []
  })
  return slots[0]?.key === 'backpack' ? slots : []
}

/** Ключ місця → id товару; null — покупець прибрав предмет; немає ключа — перший, найпопулярніший. */
export type Choice = Record<string, number | null>

export function chosen(slot: Slot, choice: Choice): ShowcaseItem | null {
  const id = choice[slot.key]
  if (id === null) return null
  return slot.items.find((i) => i.id === id) ?? slot.items[0]
}

export function next(slot: Slot, choice: Choice): number {
  const at = slot.items.indexOf(chosen(slot, choice)!)
  return slot.items[(at + 1) % slot.items.length].id
}

const KEY = 'kit'

export function loadChoice(): Choice {
  try {
    const data: unknown = JSON.parse(sessionStorage.getItem(KEY) ?? '{}')
    return data && typeof data === 'object' && !Array.isArray(data) ? (data as Choice) : {}
  } catch {
    return {}
  }
}

export function saveChoice(choice: Choice): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(choice))
  } catch {
    // приватний режим — набір живе, поки відкрита сторінка
  }
}
