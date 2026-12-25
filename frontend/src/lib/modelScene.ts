/** Сцена three.js для однієї GLB-моделі. Імпортувати лише через import(): це окремий файл сайту. */
import {
  AmbientLight,
  Box3,
  MathUtils,
  Mesh,
  NeutralToneMapping,
  PerspectiveCamera,
  PMREMGenerator,
  Scene,
  Sphere,
  Spherical,
  Texture,
  Vector3,
  WebGLRenderer,
  type Material,
  type Object3D,
} from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'

export type ModelScene = {
  /** Повернути на кут (радіани): навколо товару й угору-вниз. */
  turn: (around: number, up: number) => void
  /** Помножити відстань: менше 1 — ближче. */
  zoom: (factor: number) => void
  reset: () => void
  dispose: () => void
}

function free(root: Object3D) {
  root.traverse((o) => {
    if (!(o instanceof Mesh)) return
    o.geometry.dispose()
    for (const m of ([] as Material[]).concat(o.material)) {
      for (const value of Object.values(m)) if (value instanceof Texture) value.dispose()
      m.dispose()
    }
  })
}

export async function openModel(host: HTMLElement, url: string, onProgress: (part: number) => void): Promise<ModelScene> {
  const renderer = new WebGLRenderer({ antialias: true, alpha: true }) // без WebGL — помилка ще до завантаження моделі
  let root: Object3D
  try {
    const gltf = await new GLTFLoader().loadAsync(url, (e) => e.lengthComputable && onProgress(e.loaded / e.total))
    root = gltf.scene
  } catch (e) {
    renderer.dispose()
    renderer.forceContextLoss()
    throw e
  }
  const ball = new Box3().setFromObject(root).getBoundingSphere(new Sphere())
  const size = ball.radius || 1
  root.position.sub(ball.center)

  const scene = new Scene()
  scene.add(root, new AmbientLight(0xffffff, 0.4))
  const light = new PMREMGenerator(renderer)
  const room = new RoomEnvironment()
  const environment = light.fromScene(room, 0.04)
  scene.environment = environment.texture
  room.dispose()
  light.dispose()
  renderer.toneMapping = NeutralToneMapping // кольори товару без «кіношного» зсуву
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))

  const camera = new PerspectiveCamera(30, 1, size / 100, size * 50)
  const controls = new OrbitControls(camera, renderer.domElement)
  controls.enablePan = false
  controls.enableDamping = !matchMedia('(prefers-reduced-motion: reduce)').matches
  controls.dampingFactor = 0.08
  renderer.domElement.style.touchAction = 'pan-y' // палець угору-вниз гортає сторінку, вбік — крутить
  // Коліщатко гортає сторінку; наближення — кнопками, двома пальцями або Ctrl + коліщатко.
  const wheel = (e: WheelEvent) => !e.ctrlKey && e.stopPropagation()
  host.addEventListener('wheel', wheel, { capture: true })

  let frame = 0
  const draw = () => {
    frame = 0
    if (controls.update()) ask() // інерція ще триває
    renderer.render(scene, camera)
  }
  const ask = () => {
    frame ||= requestAnimationFrame(draw)
  }
  controls.addEventListener('change', ask)
  controls.addEventListener('start', ask)

  const reset = () => {
    const half = MathUtils.degToRad(camera.fov / 2)
    const distance = (size / Math.sin(Math.atan(Math.tan(half) * Math.min(camera.aspect, 1)))) * 1.02
    controls.minDistance = distance * 0.3
    controls.maxDistance = distance * 1.4
    camera.position.setFromSpherical(new Spherical(distance, Math.PI / 2 - 0.2, 0.45))
    ask()
  }
  const resize = () => {
    const { clientWidth: w, clientHeight: h } = host
    if (!w || !h) return
    renderer.setSize(w, h)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    ask()
  }
  host.append(renderer.domElement)
  const watcher = new ResizeObserver(resize)
  watcher.observe(host)
  resize()
  reset()

  const move = (change: (s: Spherical) => void) => {
    const s = new Spherical().setFromVector3(new Vector3().copy(camera.position))
    change(s)
    s.phi = MathUtils.clamp(s.phi, 0.05, Math.PI - 0.05)
    s.radius = MathUtils.clamp(s.radius, controls.minDistance, controls.maxDistance)
    camera.position.setFromSpherical(s)
    ask()
  }
  return {
    // Товар повертається праворуч, коли камера йде ліворуч.
    turn: (around, up) =>
      move((s) => {
        s.theta -= around
        s.phi += up
      }),
    zoom: (factor) => move((s) => (s.radius *= factor)),
    reset,
    dispose: () => {
      cancelAnimationFrame(frame)
      watcher.disconnect()
      host.removeEventListener('wheel', wheel, { capture: true })
      controls.dispose()
      free(root)
      environment.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
      renderer.domElement.remove()
    },
  }
}
