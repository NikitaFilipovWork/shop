type Connection = { saveData?: boolean; effectiveType?: string }

/** Модель і кадри важчі за фото: на повільному чи дорогому інтернеті самі не відкриваються. */
export const slowNetwork = () => {
  const c = (navigator as { connection?: Connection }).connection
  return c?.saveData === true || /2g|3g/.test(c?.effectiveType ?? '')
}
