import { useEffect, useLayoutEffect, useRef } from 'react'
import { useLocation, useNavigationType } from 'react-router-dom'

/** Позиції прокрутки сторінок, де вже був покупець (ключ — запис в історії браузера). */
const positions = new Map<string, number>()

/** Прокрутка як у великих магазинах:
 *  - нова сторінка відкривається згори (зміна фільтра чи кольору в ?параметрах — без стрибка);
 *  - «Назад» повертає туди, де покупець був, навіть якщо товари догружаються після переходу. */
export function useScrollMemory() {
  const location = useLocation()
  const navType = useNavigationType()
  // Інша сторінка каталогу (?page=2) — теж нова сторінка.
  const place = `${location.pathname}#${new URLSearchParams(location.search).get('page') ?? 1}`
  const lastPlace = useRef(place)
  const key = location.key

  useEffect(() => {
    if ('scrollRestoration' in history) history.scrollRestoration = 'manual'
  }, [])

  // Запамʼятовуємо позицію поточної сторінки, поки покупець гортає. useLayoutEffect — щоб слухач
  // знявся ще до того, як браузер «підрізав» прокрутку під коротшу нову сторінку.
  useLayoutEffect(() => {
    const save = () => positions.set(key, window.scrollY)
    window.addEventListener('scroll', save, { passive: true })
    return () => window.removeEventListener('scroll', save)
  }, [key])

  useEffect(() => {
    const samePage = lastPlace.current === place
    lastPlace.current = place
    if (navType !== 'POP') {
      if (!samePage) window.scrollTo(0, 0)
      return
    }
    const target = positions.get(key)
    if (!target) return
    // Сторінка ще догружається: чекаємо, доки стане достатньо довгою (до ~1,5 с), потім прокручуємо.
    let tries = 0
    let timer: ReturnType<typeof setTimeout>
    const restore = () => {
      const room = document.documentElement.scrollHeight - window.innerHeight
      if (room >= target || ++tries >= 30) window.scrollTo(0, target)
      else timer = setTimeout(restore, 50)
    }
    restore()
    return () => clearTimeout(timer)
  }, [key, place, navType])
}
