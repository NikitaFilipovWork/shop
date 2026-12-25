import { useEffect, useRef, type KeyboardEvent, type MouseEvent, type PointerEvent } from 'react'

const MAX_Y = 32
const MAX_X = 14
const STEP = 8
const clamp = (v: number, max: number) => Math.max(-max, Math.min(max, v))

/** Поворот сцени мишею, пальцем чи стрілками. Кути — у CSS-змінних, тож React під час руху не перемальовує нічого. */
export function useTurn<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const state = useRef({ x: 0, y: 0, vx: 0, vy: 0, px: 0, py: 0, down: false, moved: false, frame: 0 })

  const apply = () => {
    const s = state.current
    s.x = clamp(s.x, MAX_X)
    s.y = clamp(s.y, MAX_Y)
    ref.current?.style.setProperty('--rx', `${Math.round(s.x * 100) / 100}deg`)
    ref.current?.style.setProperty('--ry', `${Math.round(s.y * 100) / 100}deg`)
  }
  const stop = () => cancelAnimationFrame(state.current.frame)
  useEffect(() => stop, [])

  /** Легка інерція після того, як відпустили. */
  const glide = () => {
    const s = state.current
    s.vx *= 0.92
    s.vy *= 0.92
    s.x += s.vx
    s.y += s.vy
    apply()
    if (Math.abs(s.vx) + Math.abs(s.vy) > 0.03) s.frame = requestAnimationFrame(glide)
  }

  const release = () => {
    const s = state.current
    if (!s.down) return
    s.down = false
    ref.current?.classList.remove('is-turning')
    if (s.moved && !matchMedia('(prefers-reduced-motion: reduce)').matches) s.frame = requestAnimationFrame(glide)
  }

  const handlers = {
    onPointerDown: (e: PointerEvent<T>) => {
      if (e.button !== 0) return
      stop()
      Object.assign(state.current, { px: e.clientX, py: e.clientY, vx: 0, vy: 0, down: true, moved: false })
    },
    onPointerMove: (e: PointerEvent<T>) => {
      const s = state.current
      if (!s.down) return
      const dx = e.clientX - s.px
      // Пальцем угору-вниз гортають сторінку, тож сцену він повертає лише вбік.
      const dy = e.pointerType === 'touch' ? 0 : e.clientY - s.py
      if (!s.moved) {
        if (Math.hypot(dx, dy) < 5) return
        s.moved = true
        e.currentTarget.setPointerCapture(e.pointerId)
        e.currentTarget.classList.add('is-turning')
      }
      s.px = e.clientX
      s.py = e.clientY
      s.vy = dx * 0.12
      s.vx = -dy * 0.08
      s.y += s.vy
      s.x += s.vx
      apply()
    },
    onPointerUp: release,
    onPointerCancel: release,
    /** Потягнули — це поворот, а не перехід на сторінку товару. */
    onClickCapture: (e: MouseEvent<T>) => {
      if (!state.current.moved) return
      e.preventDefault()
      e.stopPropagation()
      state.current.moved = false
    },
    onKeyDown: (e: KeyboardEvent<T>) => {
      const s = state.current
      const turn: Record<string, () => void> = {
        ArrowLeft: () => (s.y -= STEP),
        ArrowRight: () => (s.y += STEP),
        ArrowUp: () => (s.x += STEP / 2),
        ArrowDown: () => (s.x -= STEP / 2),
        Home: () => (s.x = s.y = 0),
      }
      if (!turn[e.key]) return
      e.preventDefault()
      stop()
      turn[e.key]()
      apply()
    },
  }
  return { ref, handlers }
}
