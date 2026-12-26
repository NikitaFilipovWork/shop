/** Що лежить у кімнаті: справжні товари (за адресою) і силуети того, чого в магазині ще немає. */
import type { Category } from '../../api'

export type Soon = { title: string; /** Як називатиметься розділ, коли річ з'явиться в магазині. */ section: RegExp }

export const SOON: Record<string, Soon> = {
  zoshyt_kosa: { title: 'Зошити в косу лінійку', section: /^зошит/i },
  zoshyt_klityn: { title: 'Зошити в клітинку', section: /^зошит/i },
  obkladynky: { title: 'Обкладинки для зошитів', section: /^обкладинк/i },
  olivets: { title: 'Простий олівець', section: /^(прост\S* олів|олівці (прост|графіт))/i },
  tochylka: { title: 'Точилка', section: /^(точилк|чинк|стругачк)/i },
  liniyka: { title: 'Лінійка', section: /^лінійк/i },
  papka_zoshyty: { title: 'Папка для зошитів', section: /^папк\S* для зошит/i },
  papka_pratsia: { title: 'Папка для праці', section: /^папк\S* для прац/i },
  papir: { title: 'Кольоровий папір', section: /^(кольоров\S* папір|папір кольор)/i },
  karton_bilyi: { title: 'Білий картон', section: /^(біл\S* картон|картон)/i },
  karton_kolir: { title: 'Кольоровий картон', section: /^(кольоров\S* картон|картон)/i },
  album: { title: 'Альбом для малювання', section: /^альбом/i },
  olivtsi: { title: 'Кольорові олівці', section: /^(кольоров\S* олів|олівці кольор)/i },
  farby: { title: 'Акварельні фарби', section: /^(акварел|фарб)/i },
  penzlyky: { title: 'Пензлики', section: /^пензл/i },
  neprolyvaika: { title: 'Стакан-непроливайка', section: /непролива/i },
  klei: { title: 'Клей-олівець', section: /^кле[йї]/i },
  nozhytsi: { title: 'Ножиці із заокругленими кінцями', section: /^ножиц/i },
  plastylin: { title: 'Пластилін', section: /^пластилін/i },
  doshka: { title: 'Дошка та стеки для пластиліну', section: /^(дошк\S* .*пластилін|стек)/i },
}

export const sectionFor = (soon: Soon, categories: Category[] | null): Category | undefined => categories?.find((c) => soon.section.test(c.name))

/** «Рюкзаки» → «Усі рюкзаки», «Канцелярія» → «Уся канцелярія». */
export const allOf = (name: string) => `${/ія$/i.test(name) ? 'Уся' : 'Усі'} ${name[0].toLowerCase()}${name.slice(1)}`
