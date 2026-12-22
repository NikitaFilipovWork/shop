import type { Category } from '../api'

/** Великі розділи: ті, що ні в що не входять (або чийого розділу немає на сайті). */
export const topCategories = (all: Category[]) => {
  const ids = new Set(all.map((c) => c.id))
  return all.filter((c) => c.parent_id === null || !ids.has(c.parent_id))
}

export const subCategories = (all: Category[], parentId: number) => all.filter((c) => c.parent_id === parentId)

/** Шлях від розділу до батька категорії (без неї самої). */
export function parentsOf(all: Category[], slug: string | undefined): Category[] {
  const path: Category[] = []
  let current = all.find((c) => c.slug === slug)
  while (current && current.parent_id !== null) {
    const parentId = current.parent_id
    current = all.find((c) => c.id === parentId)
    if (!current || path.includes(current)) break
    path.unshift(current)
  }
  return path
}
