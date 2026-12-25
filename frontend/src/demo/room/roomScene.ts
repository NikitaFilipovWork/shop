/** Кімната в three.js: запечене світло, товари на своїх місцях, «взяти в руки». Імпортувати лише через import(). */
import {
  Box3,
  DirectionalLight,
  Euler,
  Group,
  LinearFilter,
  LinearMipmapLinearFilter,
  MathUtils,
  Mesh,
  MeshBasicMaterial,
  NeutralToneMapping,
  OrthographicCamera,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  Quaternion,
  Raycaster,
  Scene,
  Texture,
  Vector2,
  Vector3,
  WebGLRenderer,
  Color,
  type Material,
  type MeshStandardMaterial,
  type Object3D,
} from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import goodsUrl from './goods.glb?url'
import placesJson from './places.json'
import roomUrl from './room.glb?url'
import { cameraAt, FOV } from './view'

const places = placesJson as Record<string, { position: number[]; quaternion: number[] }>
const DRAG = 24 // градусів убік, поки тягнуть кімнату
const FLY = 0.85 // секунд до рук і назад
const SKY = new Color('#eef1fb')

export type RoomOptions = {
  /** Які товари показувати: чого немає в каталозі, того немає й у кімнаті. */
  slugs: string[]
  /** Цінники: сцена сама ставить їх над речами. */
  tags: Map<string, HTMLElement>
  onProgress: (part: number) => void
  onPick: (slug: string) => void
  /** Повна модель: у кімнаті лежать полегшені. */
  fullModel: (slug: string) => string | null
}
export type RoomScene = {
  goTo: (progress: number) => void
  focus: (slug: string | null) => void
  turn: (around: number, up: number) => void
  dispose: () => void
}

type Thing = { slug: string; pivot: Group; lite: Object3D; full: Object3D | null; home: Vector3; rest: Quaternion; center: Vector3; size: Vector3; box: Box3; top: Vector3 }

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
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)

export async function openRoom(host: HTMLElement, options: RoomOptions): Promise<RoomScene> {
  const renderer = new WebGLRenderer({ antialias: true }) // без WebGL — помилка ще до завантаження
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches
  const loader = new GLTFLoader()
  let roomRoot: Object3D
  let goodsRoot: Object3D
  try {
    const parts = [0, 0]
    const load = (url: string, i: number) =>
      loader.loadAsync(url, (e) => {
        if (e.lengthComputable) parts[i] = e.loaded / e.total
        options.onProgress((parts[0] + parts[1]) / 2)
      })
    const [room, goods] = await Promise.all([load(roomUrl, 0), load(goodsUrl, 1)])
    roomRoot = room.scene
    goodsRoot = goods.scene
  } catch (e) {
    renderer.dispose()
    renderer.forceContextLoss()
    throw e
  }

  renderer.toneMapping = NeutralToneMapping
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  renderer.autoClear = false
  const scene = new Scene()
  scene.background = SKY
  const sharp = renderer.capabilities.getMaxAnisotropy()
  roomRoot.traverse((o) => {
    if (!(o instanceof Mesh)) return
    // Світло й тіні вже намальовані на картинці: показуємо її як є.
    const baked = o.material as MeshStandardMaterial
    const map = baked.map!
    map.anisotropy = sharp
    map.minFilter = LinearMipmapLinearFilter
    map.magFilter = LinearFilter
    o.material = new MeshBasicMaterial({ map, toneMapped: false, side: baked.side })
    baked.dispose()
  })
  scene.add(roomRoot)
  // Речі освітлює сама кімната: її панорама від парти.
  const pmrem = new PMREMGenerator(renderer)
  const environment = pmrem.fromScene(scene, 0.02, 0.1, 100, { position: new Vector3(0, 11, 2) })
  pmrem.dispose()
  const hands = new Scene() // річ, яку взяли: малюється поверх кімнати
  for (const s of [scene, hands]) {
    s.environment = environment.texture
    s.environmentIntensity = 1.05
    const sun = new DirectionalLight('#fff1dc', 0.9)
    sun.position.set(-10, 7, 9)
    s.add(sun)
  }

  const things = new Map<string, Thing>()
  for (const slug of options.slugs) {
    const lite = goodsRoot.getObjectByName(slug)
    const place = places[slug]
    if (!lite || !place) continue
    lite.removeFromParent()
    const own = new Box3().setFromObject(lite)
    const center = own.getCenter(new Vector3())
    lite.position.sub(center)
    const rest = new Quaternion().fromArray(place.quaternion)
    const home = center.clone().applyQuaternion(rest).add(new Vector3().fromArray(place.position))
    const pivot = new Group().add(lite)
    pivot.position.copy(home)
    pivot.quaternion.copy(rest)
    scene.add(pivot)
    const box = new Box3().setFromObject(pivot)
    // Ярличок — над річчю; якщо вона лежить, то над дальнім краєм, щоб не закривати малюнок.
    const lies = box.max.y - box.min.y < box.max.z - box.min.z
    const top = new Vector3((box.min.x + box.max.x) / 2, box.max.y, lies ? box.min.z : (box.min.z + box.max.z) / 2)
    things.set(slug, { slug, pivot, lite, full: null, home, rest, center, size: own.getSize(new Vector3()), box: box.expandByScalar(0.12), top })
  }

  const veil = new MeshBasicMaterial({ color: SKY, transparent: true, opacity: 0, depthTest: false, depthWrite: false, toneMapped: false })
  const curtain = new Scene().add(new Mesh(new PlaneGeometry(2, 2), veil))
  const flat = new OrthographicCamera(-1, 1, 1, -1, -1, 1)
  const camera = new PerspectiveCamera(FOV, 1, 0.5, 120)

  let wanted = 0 // куди прокрутили
  let progress = 0 // де камера
  let drag = 0 // кімнату тягнуть убік
  let dragNow = 0
  const peek = new Vector2() // камера ледь іде за курсором
  const peekNow = new Vector2()
  let held: Thing | null = null
  let leaving: Thing | null = null
  let part = 0 // 0 — на місці, 1 — у руках
  let spin = 0
  let lean = 0
  let speed = 0
  let width = 1
  let height = 1
  let last = 0
  let frame = 0
  let closed = false

  /** Скільки пікселів сцени знизу сховано за краєм вікна (поки видно шапку сайту). */
  const hidden = () => MathUtils.clamp(host.getBoundingClientRect().bottom - innerHeight, 0, height * 0.6)

  const put = (t: Thing) => {
    const k = ease(part)
    const phone = width < 760
    const cut = hidden()
    const seen = height - cut
    const [vw, vh] = phone ? [0.8, 0.46] : [0.5, 0.72] // решту займає картка товару
    const half = Math.tan(MathUtils.degToRad(FOV / 2))
    const around = Math.hypot(t.size.x, t.size.z)
    const h = Math.max(t.size.y / ((vh * seen) / height), around / (vw * camera.aspect))
    const far = h / 2 / half + around / 2
    const full = 2 * half * far
    const x = phone ? 0 : -0.17 * full * camera.aspect
    const y = (phone ? 0.17 : 0.01) * full * (seen / height)
    const at = camera.localToWorld(new Vector3(x, y, -far))
    const pose = camera.quaternion.clone().multiply(new Quaternion().setFromEuler(new Euler(0.16 + lean, -0.4 + spin, 0, 'XYZ')))
    t.pivot.position.lerpVectors(t.home, at, k)
    t.pivot.quaternion.slerpQuaternions(t.rest, pose, k)
  }
  const lighten = (t: Thing) => {
    if (!t.full) return
    t.full.removeFromParent()
    free(t.full)
    t.full = null
    t.lite.visible = true
  }
  const land = (t: Thing) => {
    scene.add(t.pivot)
    t.pivot.position.copy(t.home)
    t.pivot.quaternion.copy(t.rest)
    lighten(t)
  }

  const draw = (now: number) => {
    frame = 0
    if (closed) return
    const dt = Math.min((now - last) / 1000, 0.1)
    last = now
    const follow = (from: number, to: number, rate: number) => {
      const v = still ? to : MathUtils.damp(from, to, rate, dt)
      return Math.abs(v - to) < 0.0004 ? to : v
    }
    progress = follow(progress, wanted, 7)
    dragNow = follow(dragNow, drag, 9)
    peekNow.set(follow(peekNow.x, peek.x, 4), follow(peekNow.y, peek.y, 4))

    const cut = hidden()
    const seen = Math.max(1, height - cut)
    const c = cameraAt(progress, width / seen)
    const yaw = MathUtils.degToRad(c.yaw + dragNow - peekNow.x * 2.4)
    const pitch = MathUtils.degToRad(Math.max(1, c.pitch + peekNow.y * 1.4))
    const target = new Vector3().fromArray(c.target)
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(c.distance).add(target)
    camera.lookAt(target)
    // Кадр будуємо для видимої частини, а сховане знизу домальовуємо.
    camera.fov = FOV
    camera.aspect = width / seen
    camera.setViewOffset(width, seen, 0, 0, width, height)
    camera.updateProjectionMatrix()
    camera.updateMatrixWorld()

    const holding = held ?? leaving
    if (holding) {
      const to = held ? 1 : 0
      part = still ? to : MathUtils.clamp(part + (held ? dt : -dt) / FLY, 0, 1)
      if (held) spin += speed * dt
      speed = MathUtils.damp(speed, 0, 3, dt)
      if (Math.abs(speed) < 0.01) speed = 0
      put(holding)
      if (!held && part === 0) {
        land(holding)
        leaving = null
      }
    }

    renderer.clear()
    renderer.render(scene, camera)
    if (held || leaving) {
      veil.opacity = 0.88 * ease(part)
      renderer.render(curtain, flat)
      renderer.clearDepth()
      renderer.render(hands, camera)
    }
    const v = new Vector3()
    for (const [slug, tag] of options.tags) {
      const t = things.get(slug)
      if (!t) continue
      v.copy(t.top).project(camera)
      tag.style.translate = `${(((v.x + 1) / 2) * width).toFixed(1)}px ${(((1 - v.y) / 2) * height).toFixed(1)}px`
    }
    const moving = progress !== wanted || dragNow !== drag || !peekNow.equals(peek) || leaving !== null || (held !== null && (part < 1 || speed !== 0))
    if (moving) ask()
  }
  const ask = () => {
    if (frame || closed) return
    frame = requestAnimationFrame((now) => {
      if (now - last > 100) last = now - 16 // після паузи не стрибаємо
      draw(now)
    })
  }

  const focus = (slug: string | null) => {
    const next = slug ? (things.get(slug) ?? null) : null
    if (next === held) return
    if (leaving && leaving !== next) land(leaving)
    if (held && next) land(held) // з рук одразу беремо іншу річ
    leaving = next ? null : held
    if (next && next !== leaving) part = held ? 0.35 : 0
    held = next
    spin = lean = speed = 0
    if (next) {
      hands.add(next.pivot)
      speed = still ? 0 : 1.1
      const url = options.fullModel(next.slug)
      if (url) {
        loader.loadAsync(url).then(
          ({ scene: full }) => {
            if (closed || held !== next || next.full) return free(full)
            full.position.sub(next.center)
            next.full = full
            next.lite.visible = false
            next.pivot.add(full)
            ask()
          },
          () => undefined, // лишається полегшена
        )
      }
    }
    ask()
  }
  const turn = (around: number, up: number) => {
    spin += around
    lean = MathUtils.clamp(lean + up, -1.3, 1.3)
    speed = 0
    ask()
  }

  // --- миша й палець: угору-вниз гортає сторінку, вбік — крутить річ або кімнату
  const canvas = renderer.domElement
  canvas.style.touchAction = 'pan-y'
  const ray = new Raycaster()
  const find = (e: PointerEvent): Thing | null => {
    const r = canvas.getBoundingClientRect()
    ray.setFromCamera(new Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), camera)
    let best: Thing | null = null
    let near = Infinity
    const hit = new Vector3()
    for (const t of things.values()) {
      if (!ray.ray.intersectBox(t.box, hit)) continue
      const d = hit.distanceTo(ray.ray.origin)
      if (d < near) [best, near] = [t, d]
    }
    return best
  }
  let grip: { x: number; y: number; far: boolean; at: number } | null = null
  const down = (e: PointerEvent) => {
    if (e.button !== 0) return
    grip = { x: e.clientX, y: e.clientY, far: false, at: e.timeStamp }
    canvas.setPointerCapture(e.pointerId)
  }
  const move = (e: PointerEvent) => {
    if (!grip) {
      if (e.pointerType !== 'mouse' || held) return
      canvas.style.cursor = find(e) ? 'pointer' : 'grab'
      if (!still) peek.set((e.clientX / innerWidth) * 2 - 1, (e.clientY / innerHeight) * 2 - 1)
      ask()
      return
    }
    const dx = e.clientX - grip.x
    const dy = e.clientY - grip.y
    if (!grip.far && Math.hypot(dx, dy) < 6) return
    grip.far = true
    const dt = Math.max(1, e.timeStamp - grip.at)
    grip.x = e.clientX
    grip.y = e.clientY
    grip.at = e.timeStamp
    canvas.style.cursor = 'grabbing'
    if (held) {
      turn(dx * 0.009, e.pointerType === 'mouse' ? dy * 0.006 : 0)
      if (!still) speed = MathUtils.clamp(((dx * 0.009) / dt) * 1000, -7, 7)
    } else drag = MathUtils.clamp(drag - dx * 0.06, -DRAG, DRAG)
    ask()
  }
  const up = (e: PointerEvent) => {
    const tap = grip && !grip.far && e.type === 'pointerup'
    grip = null
    canvas.style.cursor = held ? 'grab' : ''
    if (tap && !held) {
      const t = find(e)
      if (t) options.onPick(t.slug)
    }
  }
  canvas.addEventListener('pointerdown', down)
  canvas.addEventListener('pointermove', move)
  canvas.addEventListener('pointerup', up)
  canvas.addEventListener('pointercancel', up)

  const resize = () => {
    if (!host.clientWidth || !host.clientHeight) return
    width = host.clientWidth
    height = host.clientHeight
    renderer.setSize(width, height)
    // Одразу, без порожнього кадру.
    cancelAnimationFrame(frame)
    frame = 0
    draw(performance.now())
  }
  host.append(canvas)
  const watcher = new ResizeObserver(resize)
  watcher.observe(host)
  resize()

  return {
    goTo: (to) => {
      if (Math.round(to) !== Math.round(wanted)) drag = 0 // біля нової зупинки дивимося прямо
      wanted = to
      ask()
    },
    focus,
    turn,
    dispose: () => {
      closed = true
      cancelAnimationFrame(frame)
      watcher.disconnect()
      for (const t of things.values()) {
        lighten(t)
        free(t.lite)
      }
      free(roomRoot)
      free(goodsRoot)
      free(curtain)
      environment.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
      canvas.remove()
    },
  }
}
