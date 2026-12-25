/** Сцена three.js для однієї GLB-моделі. Імпортувати лише через import(): це окремий файл сайту. */
import {
  AmbientLight,
  Box3,
  CanvasTexture,
  MathUtils,
  Mesh,
  MeshBasicMaterial,
  NeutralToneMapping,
  PerspectiveCamera,
  PlaneGeometry,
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

const INTRO = 16_000 // мс на вступний оберт
const UP = new Vector3(0, 1, 0)

/** М'яка тінь на підлозі: товар стоїть, а не висить. Знизу її не видно. */
function shadow(w: number, d: number): Mesh {
  const c = Object.assign(document.createElement('canvas'), { width: 128, height: 128 })
  const g = c.getContext('2d')!
  const spot = g.createRadialGradient(64, 64, 0, 64, 64, 64)
  for (const [at, a] of [[0, 0.5], [0.45, 0.3], [0.75, 0.08], [1, 0]]) spot.addColorStop(at, `rgba(20,24,60,${a})`)
  g.fillStyle = spot
  g.fillRect(0, 0, 128, 128)
  const mesh = new Mesh(new PlaneGeometry(w, d), new MeshBasicMaterial({ map: new CanvasTexture(c), transparent: true, depthWrite: false, toneMapped: false }))
  mesh.rotation.x = -Math.PI / 2
  return mesh
}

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
  const box = new Box3().setFromObject(root)
  const ball = box.getBoundingSphere(new Sphere())
  const size = ball.radius || 1
  const { x: w, y: h, z: d } = box.getSize(new Vector3())
  const around = Math.hypot(w, d) / 2 // найширше місце за повний оберт
  root.position.sub(ball.center)

  const scene = new Scene()
  scene.add(root, new AmbientLight(0xffffff, 0.4))
  const shade = shadow(w * 1.9, d * 1.9)
  shade.position.y = -h / 2 - h * 0.002
  scene.add(shade)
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

  // Один повільний оберт на початку показує, що це не фото. Будь-який дотик чи клавіша його зупиняє.
  let left = controls.enableDamping ? INTRO : 0
  let last = 0
  let visible = true
  let frame = 0
  const draw = (now: number) => {
    frame = 0
    if (left > 0 && visible) {
      const step = Math.min(now - last, 50)
      last = now
      left -= step
      camera.position.applyAxisAngle(UP, (-2 * Math.PI * step) / INTRO)
      ask()
    }
    if (controls.update()) ask() // інерція ще триває
    renderer.render(scene, camera)
  }
  const ask = () => {
    frame ||= requestAnimationFrame(draw)
  }
  controls.addEventListener('change', ask)
  const stop = () => {
    left = 0
    ask()
  }
  controls.addEventListener('start', stop)

  const reset = () => {
    const half = MathUtils.degToRad(camera.fov / 2)
    const distance = Math.max(h / 2, around / camera.aspect) * (1.2 / Math.tan(half)) + around * 0.6 // з невеликим полем по краях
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
  // Товар прогорнули за екран — оберт чекає, телефон не гріється.
  const seen = new IntersectionObserver(([e]) => {
    visible = e.isIntersecting
    if (visible) ask()
  })
  seen.observe(host)
  resize()
  reset()

  const move = (change: (s: Spherical) => void) => {
    stop()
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
    reset: () => {
      stop()
      reset()
    },
    dispose: () => {
      cancelAnimationFrame(frame)
      watcher.disconnect()
      seen.disconnect()
      host.removeEventListener('wheel', wheel, { capture: true })
      controls.dispose()
      free(root)
      free(shade)
      environment.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
      renderer.domElement.remove()
    },
  }
}
