/** Моделі, побудовані за фото: ім'я файла — адреса товару. Лише для тестового сайту, на справжньому їх додають в адмінці. */
const files = import.meta.glob<string>('./models/*.glb', { eager: true, query: '?url', import: 'default' })

export const demoModel = (slug: string): string | null => files[`./models/${slug}.glb`] ?? null
