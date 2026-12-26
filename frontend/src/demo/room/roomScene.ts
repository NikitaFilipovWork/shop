/** Кімната в three.js: запечене світло, речі на своїх місцях, «взяти в руки», наближення. Імпортувати лише через import(). */
import {
  AdditiveBlending,
  Box3,
  BufferGeometry,
  CanvasTexture,
  Color,
  DirectionalLight,
  Euler,
  Float32BufferAttribute,
  Group,
  HemisphereLight,
  MathUtils,
  Mesh,
  MeshBasicMaterial,
  OrthographicCamera,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  Points,
  PointsMaterial,
  Quaternion,
  Raycaster,
  Scene,
  Texture,
  Vector2,
  Vector3,
  WebGLRenderer,
  type IUniform,
  type Material,
  type Object3D,
} from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { spread, type Label } from './labels'
import { bake, paintSky, toneMap } from './materials'
import { cameraAt } from './view'
import bigUrl from './room-hi.glb?url'
import room from './room.json'
import smallUrl from './room-lo.glb?url'

const FLY = 0.85 // секунд до рук і назад
const SKY = new Color('#eef1fb')
const CLOSEST = 4 // у стільки разів можна наблизити кімнату
const STEP = 1.6 // одне натискання «+»
const REACH = 26 // пікселів повз річ, коли палець усе одно в неї влучив

export type RoomOptions = {
  /** Які речі показувати: чого немає в каталозі, того немає й у кімнаті. */
  things: string[]
  /** Ярлички: сцена сама ставить їх над речами. */
  tags: Map<string, HTMLElement>
  /** Ярлички не речей, а місць: назви зупинок. */
  spots: Record<string, number[]>
  onProgress: (part: number) => void
  onPick: (name: string) => void
  /** Чи можна ще наблизити й віддалити; near — дивимося зблизька, назви місць заважають. */
  onZoom: (can: { in: boolean; out: boolean; near: boolean }) => void
  /** Віддаляють далі нікуди: час показати всю кімнату. */
  onOut: () => void
  /** Пристрій забрав пам'ять у 3D. */
  onLost: () => void
  /** Повна модель товару: у кімнаті лежать полегшені. */
  fullModel: (name: string) => string | null
}
export type RoomScene = {
  goTo: (progress: number) => void
  focus: (name: string | null) => void
  /** Крутить річ у руках, а без неї — оглядає кімнату. Кути в радіанах. */
  turn: (around: number, up: number) => void
  zoom: (step: number) => void
  dispose: () => void
}

type Thing = { name: string; pivot: Group; lite: Object3D; full: Object3D | null; home: Vector3; rest: Quaternion; size: Vector3; /** Лежить: щоб показати, піднімаємо до глядача. */ flat: boolean; box: Box3; top: Vector3; held: IUniform<number> }

function free(root: Object3D) {
  root.traverse((o) => {
    if (!(o instanceof Mesh || o instanceof Points)) return
    o.geometry.dispose()
    for (const m of ([] as Material[]).concat(o.material)) {
      for (const value of Object.values(m)) if (value instanceof Texture) value.dispose()
      m.dispose()
    }
  })
}
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)

/** М'яке сяйво навколо лампочок гірлянди. */
function glow() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 64
  const c = canvas.getContext('2d')!
  const g = c.createRadialGradient(32, 32, 0, 32, 32, 32)
  g.addColorStop(0, 'rgba(255,205,130,.75)')
  g.addColorStop(0.25, 'rgba(255,190,110,.28)')
  g.addColorStop(1, 'rgba(255,180,100,0)')
  c.fillStyle = g
  c.fillRect(0, 0, 64, 64)
  const at = new BufferGeometry().setAttribute('position', new Float32BufferAttribute(room.bulbs.flat(), 3))
  return new Points(at, new PointsMaterial({ map: new CanvasTexture(canvas), size: 2.6, transparent: true, depthWrite: false, blending: AdditiveBlending, toneMapped: false }))
}

export async function openRoom(host: HTMLElement, options: RoomOptions): Promise<RoomScene> {
  const renderer = new WebGLRenderer({ antialias: true, powerPreference: 'high-performance' }) // без WebGL — помилка ще до завантаження
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches
  const memory = (navigator as { deviceMemory?: number }).deviceMemory ?? 8
  const small = Math.min(innerWidth, innerHeight) < 600 || memory < 4 || renderer.capabilities.maxTextureSize < 4096
  const loader = new GLTFLoader()
  let root: Object3D
  try {
    const size = small ? room.bytes.lo : room.bytes.hi
    root = (await loader.loadAsync(small ? smallUrl : bigUrl, (e) => options.onProgress(Math.min(1, e.loaded / size)))).scene
  } catch (e) {
    renderer.dispose()
    renderer.forceContextLoss()
    throw e
  }

  toneMap(renderer)
  let ratio = Math.min(devicePixelRatio, 2)
  renderer.setPixelRatio(ratio)
  renderer.autoClear = false
  const sharp = Math.min(small ? 4 : 8, renderer.capabilities.getMaxAnisotropy())
  const scene = new Scene()
  scene.background = SKY
  const things = new Map<string, Thing>()
  for (const name of Object.keys(room.things)) {
    const lite = root.getObjectByName(name)
    if (!lite) continue
    lite.removeFromParent()
    if (!options.things.includes(name)) {
      free(lite)
      continue
    }
    const rest = lite.quaternion.clone()
    const at = lite.position.clone()
    lite.position.set(0, 0, 0)
    lite.quaternion.identity()
    const own = new Box3().setFromObject(lite)
    const center = own.getCenter(new Vector3())
    const size = own.getSize(new Vector3())
    lite.position.copy(center).negate()
    const home = center.applyQuaternion(rest).add(at)
    const pivot = new Group().add(lite)
    pivot.position.copy(home)
    pivot.quaternion.copy(rest)
    scene.add(pivot)
    const held = { value: 0 }
    bake(lite, held, sharp)
    const box = new Box3().setFromObject(pivot)
    // Ярличок — над річчю; якщо вона лежить, то над дальнім краєм, щоб не закривати малюнок.
    const lies = box.max.y - box.min.y < box.max.z - box.min.z
    const top = new Vector3((box.min.x + box.max.x) / 2, box.max.y, lies ? MathUtils.lerp(box.min.z, box.max.z, 0.2) : (box.min.z + box.max.z) / 2)
    const flat = size.y < 0.6 * size.z
    things.set(name, { name, pivot, lite, full: null, home, rest, size, flat, box: box.expandByScalar(0.1), top, held })
  }
  bake(root, { value: 0 }, sharp)
  paintSky(root)
  scene.add(root)

  // Відблиски: панорама самої кімнати.
  const pmrem = new PMREMGenerator(renderer)
  scene.background = new Color(0.75, 0.68, 0.6) // м'яке світло з-за спини глядача
  const environment = pmrem.fromScene(scene, 0.01, 0.1, 100, { position: new Vector3(0, 10, 7) })
  scene.background = SKY
  pmrem.dispose()
  const halos = glow()
  scene.add(halos)
  const hands = new Scene() // річ, яку взяли: малюється поверх кімнати
  scene.environment = hands.environment = environment.texture
  hands.environmentIntensity = 0.55
  hands.add(new HemisphereLight('#ffffff', '#e4e4f2', 3))
  const sun = new DirectionalLight('#fff6ea', 3.2)
  sun.position.set(-10, 9, 10)
  hands.add(sun)

  const veil = new MeshBasicMaterial({ color: SKY, transparent: true, opacity: 0, depthTest: false, depthWrite: false, toneMapped: false })
  const curtain = new Scene().add(new Mesh(new PlaneGeometry(2, 2), veil))
  const flat = new OrthographicCamera(-1, 1, 1, -1, -1, 1)
  const camera = new PerspectiveCamera(32, 1, 1, 160)

  let wanted = 0 // куди прокрутили
  let progress = 0 // де камера
  const look = new Vector2() // кімнату оглядають: кути в градусах
  const lookNow = new Vector2()
  const peek = new Vector2() // камера ледь іде за курсором
  const peekNow = new Vector2()
  // Наближення: у скільки разів і куди дивимося (від −1 до 1 у звичайному кадрі).
  const lens = { zoom: 1, x: 0, y: 0 }
  const lensNow = { ...lens }
  let held: Thing | null = null
  let leaving: Thing | null = null
  let part = 0 // 0 — на місці, 1 — у руках
  let spin = 0
  let lean = 0
  let speed = 0
  let near = 1 // наближення речі в руках
  let nearNow = 1
  let width = 1
  let height = 1
  let seen = 1 // висота видимої частини сцени
  let last = 0
  let frame = 0
  let slow = 0
  let closed = false

  /** Скільки пікселів сцени знизу сховано за краєм вікна (поки видно шапку сайту). */
  const hidden = () => MathUtils.clamp(host.getBoundingClientRect().bottom - innerHeight, 0, height * 0.6)

  const put = (t: Thing) => {
    const k = ease(part)
    const phone = width < 760
    const [vw, vh] = phone ? [0.78, 0.42] : [0.5, 0.7] // решту займає картка товару
    const half = Math.tan(MathUtils.degToRad(camera.fov / 2))
    const tilt = t.flat ? 1.08 : 0
    const { x: w, y: tallness, z: d } = t.size
    const tall = tallness * Math.cos(tilt) + d * Math.sin(tilt)
    const around = Math.hypot(w, tallness * Math.sin(tilt) + d * Math.cos(tilt))
    const roll = tall > 5 * around ? 0.5 : 0 // ручку й олівець тримають навскіс
    const h = Math.max(tall / ((vh * seen) / height), around / (vw * camera.aspect))
    const far = h / 2 / half + around / 2
    const full = 2 * half * far
    const x = phone ? 0 : -0.17 * full * camera.aspect
    const y = (phone ? 0.17 : 0.01) * full * (seen / height)
    const at = camera.localToWorld(new Vector3(x, y, -far).divideScalar(nearNow))
    const pose = camera.quaternion
      .clone()
      .multiply(new Quaternion().setFromEuler(new Euler(0.16 + lean, 0, 0)))
      .multiply(new Quaternion().setFromEuler(new Euler(0, 0, -roll)))
      .multiply(new Quaternion().setFromEuler(new Euler(tilt, spin - (t.flat ? 0.25 : 0.4), 0, 'YXZ')))
    t.pivot.position.lerpVectors(t.home, at, k)
    t.pivot.quaternion.slerpQuaternions(t.rest, pose, k)
    t.held.value = k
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
    t.held.value = 0
    lighten(t)
  }

  const point = new Vector3()
  const label = (names: string[], from: (name: string) => Vector3 | undefined) => {
    const list: { el: HTMLElement; at: Label }[] = []
    for (const name of names) {
      const el = options.tags.get(name)
      const top = el && from(name)
      if (!el || !top || el.style.visibility === 'hidden') continue
      point.copy(top).project(camera)
      list.push({ el, at: { x: ((point.x + 1) / 2) * width, y: ((1 - point.y) / 2) * height, w: el.offsetWidth, h: el.offsetHeight } })
    }
    spread(
      list.map((l) => l.at),
      width,
      8,
    ).forEach((p, i) => {
      const { el } = list[i]
      el.style.translate = `${p.x.toFixed(1)}px ${p.y.toFixed(1)}px`
      el.style.setProperty('--thread', `${p.thread.toFixed(1)}px`)
      el.style.setProperty('--shift', `${p.shift.toFixed(1)}px`)
    })
  }

  /** Тримає край кімнати в кадрі: далі за нього відсунути не можна. */
  const fence = () => {
    lens.zoom = MathUtils.clamp(lens.zoom, 0.7, CLOSEST)
    const free = Math.max(0, 1 - 1 / lens.zoom)
    lens.x = MathUtils.clamp(lens.x, -free, free)
    lens.y = MathUtils.clamp(lens.y, -free, free)
  }
  let could = ''
  const tell = () => {
    const can = {
      in: held ? near < 2.5 : lens.zoom < CLOSEST - 0.01,
      out: held ? near > 1.01 : lens.zoom > 1.01 || Math.round(wanted) > 0,
      near: lens.zoom > 1.3,
    }
    const now = Object.values(can).join()
    if (now !== could) options.onZoom(can)
    could = now
    canvas.style.touchAction = lens.zoom > 1.01 || held ? 'none' : 'pan-y'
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
    lookNow.set(follow(lookNow.x, look.x, 9), follow(lookNow.y, look.y, 9))
    peekNow.set(follow(peekNow.x, peek.x, 4), follow(peekNow.y, peek.y, 4))
    const open = held ? { zoom: 1, x: 0, y: 0 } : lens // у руках — звичайний кадр
    lensNow.zoom = follow(lensNow.zoom, open.zoom, 10)
    lensNow.x = follow(lensNow.x, open.x, 10)
    lensNow.y = follow(lensNow.y, open.y, 10)
    nearNow = follow(nearNow, near, 10)

    seen = Math.max(1, height - hidden())
    const c = cameraAt(progress, width / seen)
    const yaw = MathUtils.degToRad(c.yaw + lookNow.x - peekNow.x * 2.2)
    const pitch = MathUtils.degToRad(MathUtils.clamp(c.pitch + lookNow.y + peekNow.y * 1.2, 1, 80))
    const target = new Vector3().fromArray(c.target)
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(c.distance).add(target)
    camera.lookAt(target)
    // Кадр будуємо для видимої частини, а сховане знизу домальовуємо; наближення — шматок більшого кадру.
    camera.fov = c.fov
    camera.aspect = width / seen
    const z = lensNow.zoom
    camera.setViewOffset(width * z, seen * z, ((lensNow.x + 1) / 2) * width * z - width / 2, ((lensNow.y + 1) / 2) * seen * z - seen / 2, width, height)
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
      veil.opacity = 0.9 * ease(part)
      renderer.render(curtain, flat)
      renderer.clearDepth()
      renderer.render(hands, camera)
    }
    label([...options.tags.keys()], (name) => things.get(name)?.top ?? (options.spots[name] && new Vector3().fromArray(options.spots[name])))

    const moving =
      progress !== wanted ||
      !lookNow.equals(look) ||
      !peekNow.equals(peek) ||
      lensNow.zoom !== open.zoom ||
      lensNow.x !== open.x ||
      lensNow.y !== open.y ||
      nearNow !== near ||
      leaving !== null ||
      (held !== null && (part < 1 || speed !== 0))
    // Слабкий пристрій: краще плавно, ніж дуже чітко.
    slow = moving && dt > 0.034 ? slow + 1 : Math.max(0, slow - 1)
    if (slow > 14 && ratio > 1) {
      slow = 0
      ratio = Math.max(1, ratio * 0.75)
      renderer.setPixelRatio(ratio)
      ask()
    }
    if (moving) ask()
  }
  const ask = () => {
    if (frame || closed) return
    frame = requestAnimationFrame((now) => {
      if (now - last > 100) last = now - 16 // після паузи не стрибаємо
      draw(now)
    })
  }

  const focus = (name: string | null) => {
    const next = name ? (things.get(name) ?? null) : null
    if (next === held) return
    if (leaving && leaving !== next) land(leaving)
    if (held && next) land(held) // з рук одразу беремо іншу річ
    leaving = next ? null : held
    if (next && next !== leaving) part = held ? 0.35 : 0
    held = next
    spin = lean = speed = 0
    near = 1
    if (next) {
      hands.add(next.pivot)
      speed = still ? 0 : next.flat ? 0.7 : 1.1
      const url = options.fullModel(next.name)
      if (url) {
        loader.loadAsync(url).then(
          ({ scene: full }) => {
            if (closed || held !== next || next.full) return free(full)
            full.position.sub(new Box3().setFromObject(full).getCenter(new Vector3()))
            next.full = full
            next.lite.visible = false
            next.pivot.add(full)
            ask()
          },
          () => undefined, // лишається полегшена
        )
      }
    }
    tell()
    ask()
  }
  const lookAround = (dx: number, dy: number) => {
    const wide = Math.round(wanted) === 0 ? 15 : 26
    look.set(MathUtils.clamp(look.x + dx, -wide, wide), MathUtils.clamp(look.y + dy, -8, 16))
  }
  const turn = (around: number, up: number) => {
    if (held) {
      spin += around
      lean = MathUtils.clamp(lean + up, -1.3, 1.3)
      speed = 0
    } else lookAround(MathUtils.radToDeg(-around) * 0.5, MathUtils.radToDeg(up) * 0.5)
    ask()
  }

  // --- миша й палець: угору-вниз гортає сторінку, вбік — крутить річ або кімнату, два пальці — наближають
  const canvas = renderer.domElement
  const local = (e: { clientX: number; clientY: number }) => {
    const r = canvas.getBoundingClientRect()
    return new Vector2(e.clientX - r.left, e.clientY - r.top)
  }
  /** Змінює наближення так, щоб місце під пальцем лишилося під пальцем. */
  const zoomTo = (zoom: number, from: Vector2, to = from) => {
    const u = (((lens.x + 1) / 2) * width * lens.zoom - width / 2 + from.x) / (width * lens.zoom)
    const v = (((lens.y + 1) / 2) * seen * lens.zoom - seen / 2 + from.y) / (seen * lens.zoom)
    lens.zoom = MathUtils.clamp(zoom, 0.7, CLOSEST)
    lens.x = ((u * width * lens.zoom - to.x + width / 2) / (width * lens.zoom)) * 2 - 1
    lens.y = ((v * seen * lens.zoom - to.y + seen / 2) / (seen * lens.zoom)) * 2 - 1
    fence()
  }
  const zoom = (step: number) => {
    if (held) near = MathUtils.clamp(near * STEP ** step, 1, 2.6)
    else if (step < 0 && lens.zoom <= 1.01) options.onOut()
    else {
      const next = lens.zoom * STEP ** step
      zoomTo(next < 1.15 ? 1 : next, new Vector2(width / 2, seen / 2))
    }
    tell()
    ask()
  }

  const ray = new Raycaster()
  const find = (at: Vector2, reach: number): Thing | null => {
    ray.setFromCamera(new Vector2((at.x / width) * 2 - 1, 1 - (at.y / height) * 2), camera)
    let best: Thing | null = null
    let close = Infinity
    const hit = new Vector3()
    for (const t of things.values()) {
      if (!ray.ray.intersectBox(t.box, hit)) continue
      const d = hit.distanceTo(ray.ray.origin)
      if (d < close) [best, close] = [t, d]
    }
    if (best || !reach) return best
    // Ручка на телефоні завтовшки з піксель: беремо найближчу річ поруч із пальцем.
    close = reach
    for (const t of things.values()) {
      hit.copy(t.home).project(camera)
      const d = Math.hypot(((hit.x + 1) / 2) * width - at.x, ((1 - hit.y) / 2) * height - at.y)
      if (d < close) [best, close] = [t, d]
    }
    return best
  }

  const fingers = new Map<number, Vector2>()
  let grip: { far: boolean; at: number } | null = null
  let pinch: { gap: number; zoom: number; near: number } | null = null
  let tapped = 0
  const middle = () => {
    const [a, b] = [...fingers.values()]
    return { at: a.clone().add(b).multiplyScalar(0.5), gap: Math.max(20, a.distanceTo(b)) }
  }
  const down = (e: PointerEvent) => {
    if (e.button !== 0) return
    fingers.set(e.pointerId, local(e))
    canvas.setPointerCapture(e.pointerId)
    if (fingers.size === 1) grip = { far: false, at: e.timeStamp }
    if (fingers.size === 2) {
      if (grip) grip.far = true
      pinch = { gap: middle().gap, zoom: lens.zoom, near }
    }
  }
  const move = (e: PointerEvent) => {
    const at = local(e)
    const before = fingers.get(e.pointerId)
    if (!before || !grip) {
      if (e.pointerType !== 'mouse' || held) return
      canvas.style.cursor = find(at, 0) ? 'pointer' : 'grab'
      if (!still) peek.set((e.clientX / innerWidth) * 2 - 1, (e.clientY / innerHeight) * 2 - 1)
      ask()
      return
    }
    if (pinch && fingers.size === 2) {
      const was = middle()
      fingers.set(e.pointerId, at)
      const now = middle()
      const k = now.gap / pinch.gap
      if (held) near = MathUtils.clamp(pinch.near * k, 1, 2.6)
      else {
        zoomTo(pinch.zoom * k, was.at, now.at)
        Object.assign(lensNow, lens) // під пальцями — без запізнення
      }
      tell()
      ask()
      return
    }
    const d = at.clone().sub(before)
    if (!grip.far && d.length() < 7) return
    grip.far = true
    const dt = Math.max(1, e.timeStamp - grip.at)
    grip.at = e.timeStamp
    fingers.set(e.pointerId, at)
    canvas.style.cursor = 'grabbing'
    if (held) {
      turn(d.x * 0.009, d.y * 0.006)
      if (!still) speed = MathUtils.clamp(((d.x * 0.009) / dt) * 1000, -7, 7)
    } else if (lens.zoom > 1.01) {
      lens.x -= (2 * d.x) / (width * lens.zoom)
      lens.y -= (2 * d.y) / (seen * lens.zoom)
      fence()
      Object.assign(lensNow, lens)
    } else lookAround(-d.x * 0.06, e.pointerType === 'mouse' ? d.y * 0.05 : 0)
    ask()
  }
  const up = (e: PointerEvent) => {
    if (!fingers.delete(e.pointerId)) return
    if (pinch) {
      pinch = null
      if (!held && lens.zoom < 1.04) {
        if (lens.zoom < 0.9) options.onOut()
        Object.assign(lens, { zoom: 1, x: 0, y: 0 })
      }
      tell()
      ask()
      return
    }
    if (fingers.size) return
    const tap = grip && !grip.far && e.type === 'pointerup'
    grip = null
    canvas.style.cursor = held ? 'grab' : ''
    if (!tap || held) return
    const at = local(e)
    const t = find(at, e.pointerType === 'mouse' ? 6 : REACH)
    if (t) return options.onPick(t.name)
    // Двічі торкнулися порожнього місця: наблизити або повернути.
    if (e.timeStamp - tapped < 350) {
      if (lens.zoom > 1.01) Object.assign(lens, { zoom: 1, x: 0, y: 0 })
      else zoomTo(2.2, at)
      tell()
      ask()
      tapped = 0
    } else tapped = e.timeStamp
  }
  const wheel = (e: WheelEvent) => {
    if (!e.ctrlKey && !e.metaKey) return // просте коліщатко гортає сторінку
    e.preventDefault()
    if (held) near = MathUtils.clamp(near * Math.exp(-e.deltaY * 0.01), 1, 2.6)
    else zoomTo(Math.max(1, lens.zoom * Math.exp(-MathUtils.clamp(e.deltaY, -40, 40) * 0.01)), local(e))
    tell()
    ask()
  }
  // Два пальці: щоб браузер не гортав і не збільшував саму сторінку.
  const two = (e: TouchEvent) => {
    if (e.touches.length > 1 && e.cancelable) e.preventDefault()
  }
  const no = (e: Event) => e.preventDefault()
  const lost = (e: Event) => {
    e.preventDefault()
    if (!closed) options.onLost()
  }
  canvas.addEventListener('pointerdown', down)
  canvas.addEventListener('pointermove', move)
  canvas.addEventListener('pointerup', up)
  canvas.addEventListener('pointercancel', up)
  canvas.addEventListener('wheel', wheel, { passive: false })
  canvas.addEventListener('touchstart', two, { passive: false })
  canvas.addEventListener('touchmove', two, { passive: false })
  canvas.addEventListener('gesturestart', no)
  canvas.addEventListener('webglcontextlost', lost)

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
  tell()
  resize()

  return {
    goTo: (to) => {
      if (Math.round(to) !== Math.round(wanted)) {
        look.set(0, 0) // біля нової зупинки дивимося прямо
        Object.assign(lens, { zoom: 1, x: 0, y: 0 })
      }
      wanted = to
      tell()
      ask()
    },
    focus,
    turn,
    zoom,
    dispose: () => {
      closed = true
      cancelAnimationFrame(frame)
      watcher.disconnect()
      for (const t of things.values()) lighten(t)
      free(scene)
      free(hands)
      free(curtain)
      environment.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
      canvas.remove()
    },
  }
}
