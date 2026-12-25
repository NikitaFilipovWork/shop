import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import type { ModelScene } from '../lib/modelScene'
import { ZoomButtons } from './ZoomButtons'

const TURN = Math.PI / 12

/** 3D-модель товару. Бібліотека three.js — окремий файл: вантажиться лише тут.
 *  poster — фото, яке видно, поки модель вантажиться; сама модель починає вантажитися після нього. */
export function ModelViewer({ url, alt, poster, auto = true }: { url: string; alt: string; poster?: string; auto?: boolean }) {
  const host = useRef<HTMLDivElement>(null)
  const scene = useRef<ModelScene | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [progress, setProgress] = useState<number | null>(null)
  const [touched, setTouched] = useState(false)
  const [started, setStarted] = useState(!poster)

  useEffect(() => {
    if (!started) return
    let closed = false
    const open = async () => {
      const { openModel } = await import('../lib/modelScene')
      if (closed || !host.current) return
      const opened = await openModel(host.current, url, (part) => !closed && setProgress(part))
      if (closed) return opened.dispose()
      scene.current = opened
      setState('ready')
    }
    open().catch(() => !closed && setState('failed'))
    return () => {
      closed = true
      scene.current?.dispose()
      scene.current = null
    }
  }, [url, started])

  const onKeyDown = (e: KeyboardEvent) => {
    const act: Record<string, (() => void) | undefined> = {
      ArrowRight: () => scene.current?.turn(TURN, 0),
      ArrowLeft: () => scene.current?.turn(-TURN, 0),
      ArrowUp: () => scene.current?.turn(0, -TURN),
      ArrowDown: () => scene.current?.turn(0, TURN),
      Home: () => scene.current?.reset(),
    }
    if (!act[e.key]) return
    e.preventDefault()
    setTouched(true)
    act[e.key]?.()
  }

  if (state === 'failed') {
    return (
      <>
        {poster && <img className="turn__poster" src={poster} alt={alt} />}
        <p role="status" className={poster ? 'turn__hint' : 'turn__message'}>
          Не вдалося показати 3D-модель{poster ? ', тому тут фото' : ''}
        </p>
      </>
    )
  }
  const ready = state === 'ready'
  return (
    <>
      <div
        ref={host}
        className="turn"
        role="group"
        tabIndex={0}
        aria-label={`3D-модель: ${alt}. Стрілки повертають, Home — на початок`}
        onKeyDown={onKeyDown}
        onPointerDown={() => setTouched(true)}
      />
      {!ready && poster && <img className="turn__poster" src={poster} alt="" onLoad={() => auto && setStarted(true)} onError={() => auto && setStarted(true)} />}
      {!started && !auto && (
        <button type="button" className="turn__hint" onClick={() => setStarted(true)}>
          Показати в 3D
        </button>
      )}
      {!ready && started && (
        <div className={poster ? 'turn__hint' : 'turn__message'} role="status">
          Завантажуємо 3D-модель…
          <progress className="turn__progress" max={1} value={progress ?? undefined} aria-label="Завантаження моделі" />
        </div>
      )}
      {ready && !touched && <p className="turn__hint">Потягніть, щоб покрутити</p>}
      {ready && <ZoomButtons onIn={() => scene.current?.zoom(0.8)} onOut={() => scene.current?.zoom(1.25)} />}
    </>
  )
}
