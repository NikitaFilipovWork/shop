import { useEffect } from 'react'
import { SHOP } from '../config'

/** Заголовок вкладки браузера (його ж бачать пошуковики й месенджери). */
export function useTitle(title: string | null | undefined) {
  useEffect(() => {
    document.title = title ? `${title} | ${SHOP.name}` : `${SHOP.name} — рюкзаки, пенали, пляшки й термоси`
  }, [title])
}
