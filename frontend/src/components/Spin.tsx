import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { ZoomButtons } from './ZoomButtons'

const PARALLEL = 4
const ZOOMS = [1, 1.5, 2, 3]
const MAX_GLIDE = 0.45 // кадрів за мить: інерція лише докручує, а не розкручує
const lessMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches

/** Кадри у пам'яті браузера. Спершу кожен четвертий, потім решта: крутити можна майже одразу. */
export function useFrames(urls: string[], start: boolean) {
  const [state, setState] = useState({ loaded: urls.map(() => false), done: 0 })
  const keep = useRef<HTMLImageElement[]>([]) // щоб браузер не викинув уже завантажене
  const key = urls.join()
  useEffect(() => {
    if (!start || !key) return
    const list = key.split(',')
    const queue = [0, 2, 1, 3].flatMap((from) => list.map((_, i) => i).filter((i) => i % 4 === from))
    let cancelled = false
    const next = () => {
      const i = queue.shift()
      if (i === undefined || cancelled) return
      const img = new Image()
      const finish = (ok: boolean) => {
        if (cancelled) return
        setState((s) => ({ loaded: ok ? s.loaded.with(i, true) : s.loaded, done: s.done + 1 }))
        next()
      }
      img.onload = () => finish(true)
      img.onerror = () => finish(false)
      img.src = list[i]
      keep.current[i] = img
    }
    for (let n = 0; n < PARALLEL; n++) next()
    return () => {
      cancelled = true
      setState({ loaded: list.map(() => false), done: 0 })
    }
  }, [key, start])
  return state
}

/** Найближчий до потрібного кадр, який уже завантажився. */
function nearest(loaded: boolean[], index: number): number {
  const n = loaded.length
  for (let d = 0; d <= n / 2; d++) {
    if (loaded[(index + d) % n]) return (index + d) % n
    if (loaded[(index - d + n) % n]) return (index - d + n) % n
  }
  return 0
}

/** Оберт товару на 360°: мишею, пальцем чи стрілками. Повна ширина — повний оберт. */
export function Spin({ frames, loaded, done, alt, onFirst }: { frames: string[]; loaded: boolean[]; done: number; alt: string; onFirst?: () => void }) {
  const n = frames.length
  const [index, setIndex] = useState(0)
  const [zoom, setZoom] = useState(0)
  const [shift, setShift] = useState(0) // зсув угору-вниз, коли збільшено; частка висоти
  const [touched, setTouched] = useState(false)
  const s = useRef({ pos: 0, v: 0, x: 0, y: 0, at: 0, down: false, frame: 0 })
  useEffect(() => () => cancelAnimationFrame(s.current.frame), [])

  const show = () => setIndex(((Math.round(s.current.pos) % n) + n) % n)
  const glide = () => {
    s.current.v *= 0.93
    s.current.pos += s.current.v
    show()
    if (Math.abs(s.current.v) > 0.02) s.current.frame = requestAnimationFrame(glide)
  }
  const limit = (value: number, scale: number) => Math.max(-(scale - 1) / 2, Math.min((scale - 1) / 2, value))

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return
    cancelAnimationFrame(s.current.frame)
    Object.assign(s.current, { x: e.clientX, y: e.clientY, v: 0, down: true })
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (!s.current.down) return
    const box = e.currentTarget.getBoundingClientRect()
    const step = ((e.clientX - s.current.x) / box.width) * n
    const dy = (e.clientY - s.current.y) / box.height
    Object.assign(s.current, { x: e.clientX, y: e.clientY, v: step, at: performance.now(), pos: s.current.pos + step })
    if (step) setTouched(true)
    if (zoom > 0) setShift((v) => limit(v + dy, ZOOMS[zoom]))
    show()
  }
  const release = () => {
    if (!s.current.down) return
    s.current.down = false
    if (performance.now() - s.current.at > 80) return // потримали на місці — далі не крутимо
    s.current.v = Math.max(-MAX_GLIDE, Math.min(MAX_GLIDE, s.current.v))
    if (!lessMotion()) s.current.frame = requestAnimationFrame(glide)
  }
  const onKeyDown = (e: KeyboardEvent) => {
    const to = { ArrowRight: s.current.pos + 1, ArrowLeft: s.current.pos - 1, Home: 0 }[e.key]
    if (to === undefined) return
    e.preventDefault()
    cancelAnimationFrame(s.current.frame)
    s.current.pos = Math.round(to)
    setTouched(true)
    show()
  }
  const zoomTo = (level: number) => {
    setZoom(level)
    setShift((v) => limit(v, ZOOMS[level]))
  }

  const degrees = Math.round((index / n) * 360)
  return (
    <>
      <div
        className="turn"
        role="slider"
        tabIndex={0}
        aria-label={`Оберт товару: ${alt}`}
        aria-valuemin={0}
        aria-valuemax={360}
        aria-valuenow={degrees}
        aria-valuetext={`${degrees}°`}
        style={{ touchAction: zoom > 0 ? 'none' : 'pan-y' }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={release}
        onPointerCancel={release}
        onKeyDown={onKeyDown}
      >
        <img
          src={frames[nearest(loaded, index)]}
          alt=""
          onLoad={onFirst}
          draggable={false}
          decoding="sync"
          style={{ transform: `translateY(${shift * 100}%) scale(${ZOOMS[zoom]})` }}
        />
      </div>
      {!touched && <p className="turn__hint">Потягніть, щоб покрутити</p>}
      {done < n && <progress className="turn__progress" max={n} value={done} aria-label="Завантаження кадрів" />}
      <ZoomButtons
        onIn={zoom < ZOOMS.length - 1 ? () => zoomTo(zoom + 1) : null}
        onOut={zoom > 0 ? () => zoomTo(zoom - 1) : null}
      />
    </>
  )
}
