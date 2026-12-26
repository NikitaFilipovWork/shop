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
  FramebufferTexture,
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
  ShaderMaterial,
  Texture,
  Vector2,
  Vector3,
  WebGLRenderer,
  type IUniform,
  type Material,
  type Object3D,
} from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { inView, spread } from './labels'
import { bake, paintSky, toneMap } from './materials'
import { axes, coarser, distance, elapsed, flight, poseAt, reach, slide, type Pose, type Slide } from './view'
import bigUrl from './room-hi.glb?url'
import room from './room.json'
import smallUrl from './room-lo.glb?url'

const FLY = 0.85 // секунд до рук і назад
const SKY = new Color('#eef1fb')
const STEP = 1.6 // одне натискання «+»
const REACH = 26 // пікселів повз річ, коли палець усе одно в неї влучив
const GIVE = 0.35 // на стільки кімната піддається за краєм
const GLIDE = 0.26 // відпустили палець — кімната ще трохи їде

export type RoomOptions = {
  /** Які речі показувати: чого немає в каталозі, того немає й у кімнаті. */
  things: string[]
  /** Ярлички: сцена сама ставить їх над речами. */
  tags: Map<string, HTMLElement>
  /** Ярлички не речей, а місць: назви зупинок. */
  spots: Record<string, number[]>
  onProgress: (part: number) => void
  /** near — річ видно зблизька; здалеку палець на телефоні ще не влучає в дрібне. */
  onPick: (name: string, near: boolean) => void
  /** Камера полетіла чи сіла: у польоті ярлички не потрібні. */
  onFly: (flying: boolean) => void
  /** Чи можна ще наблизити й віддалити; near — дивимося зблизька, назви місць заважають. */
  onZoom: (can: { in: boolean; out: boolean; near: boolean }) => void
  /** Віддаляють далі нікуди: час показати всю кімнату. */
  onOut: () => void
  /** Торкнулися повз річ у руках: її час покласти. */
  onDrop: () => void
  /** Пристрій забрав пам'ять у 3D. */
  onLost: () => void
  /** Повна модель товару: у кімнаті лежать полегшені. */
  fullModel: (name: string) => string | null
}
export type RoomScene = {
  /** Летить до зони. */
  goTo: (stop: number) => void
  /** cover — скільки пікселів знизу закриває картка товару. */
  focus: (name: string | null, under: number, beside: number) => void
  /** Крутить річ у руках, а без неї — рухає кімнату. Кути в радіанах. */
  turn: (around: number, up: number) => void
  zoom: (step: number) => void
  /** З'явилися інші ярлички: виміряти їх і поставити на місця. */
  refresh: () => void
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
  // Кімната стоїть — малюємо найчіткіше; рухається — телефону легше з меншою картинкою, і ока це не ловить.
  const sharpest = Math.min(devicePixelRatio, 2)
  let quick = small ? Math.min(sharpest, 1.5) : sharpest
  let ratio = sharpest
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
  bake(root, { value: 0 }, sharp, small)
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
  // Річ у руках крутять, а кімната за нею стоїть: досить одного її знімка.
  const back = new ShaderMaterial({
    uniforms: { map: { value: null as FramebufferTexture | null } },
    vertexShader: 'varying vec2 at; void main() { at = uv; gl_Position = vec4( position.xy, 0., 1. ); }',
    fragmentShader: 'uniform sampler2D map; varying vec2 at; void main() { gl_FragColor = texture2D( map, at ); }',
    depthTest: false,
    depthWrite: false,
    toneMapped: false,
  })
  const backdrop = new Scene().add(new Mesh(new PlaneGeometry(2, 2), back))
  const forget = () => {
    back.uniforms.map.value?.dispose()
    back.uniforms.map.value = null
  }
  const camera = new PerspectiveCamera(32, 1, 1, 160)

  const START: Slide = { x: 0, y: 0, zoom: 1 }
  let stop = 0
  let fly: (ReturnType<typeof flight> & { t: number }) | null = null
  let want: Slide = START // куди посунули й наблизили
  const now: Slide = { ...START } // де камера зараз
  let gripping = false
  const peek = new Vector2() // камера ледь іде за курсором
  const peekNow = new Vector2()
  let held: Thing | null = null
  let leaving: Thing | null = null
  let cover = 0 // картка товару закриває низ
  let coverNow = 0
  let side = 0 // або бік
  let part = 0 // 0 — на місці, 1 — у руках
  let spin = 0
  let lean = 0
  let speed = 0
  let near = 1 // наближення речі в руках
  let nearNow = 1
  let width = 1
  let height = 1
  let last = 0
  let frame = 0
  let slow = 0
  let rested = true // кімната стояла: перший кадр починаємо м'яко
  let still_ = 0 // таймер: кімната зупинилася
  let closed = false

  const closest = () => (stop === 0 ? 4.5 : 3)
  const base = () => (fly ? fly.at(fly.t) : poseAt(stop, width / height))
  /** Камера разом із тим, що посунули й наблизили. Збоку видно, що кімната справжня: рух ледь повертає її. */
  const pose = (): Pose => {
    const p = base()
    const { right, up } = axes(p)
    const half = (p.size * width) / height / 2
    return {
      target: p.target.map((v, k) => v + right[k] * now.x + up[k] * now.y),
      yaw: p.yaw + MathUtils.clamp((now.x / half) * (width > height ? 34 : 14), -16, 16),
      pitch: p.pitch + (stop === 0 ? (now.zoom - 1) * 4 : 0),
      fov: p.fov,
      size: p.size / now.zoom,
    }
  }
  const half = () => {
    const { size } = base()
    return { x: (size * width) / height / 2, y: size / 2 }
  }
  /** Тримає кімнату в кадрі. Поки тягнуть пальцем, край пружинить. */
  const fence = (s: Slide, give = 0, back = give): Slide => {
    const zoom = MathUtils.clamp(s.zoom, give ? 0.75 : 1, closest())
    const r = reach(stop, width / height, zoom)
    const hold = (v: number, [lo, hi]: number[]) => (v < lo ? lo - (lo - v) * back : v > hi ? hi + (v - hi) * back : v)
    return { zoom, x: hold(s.x, r.x), y: hold(s.y, r.y) }
  }

  const put = (t: Thing) => {
    const k = ease(part)
    const phone = coverNow > 0 // картка знизу, а не збоку
    const open = Math.max(120, height - coverNow) / height // решту займає картка товару
    const [vw, vh] = phone ? [0.8, 0.78 * open] : [Math.min(0.5, 0.86 * (1 - side / width)), 0.7]
    const half = Math.tan(MathUtils.degToRad(camera.fov / 2))
    const tilt = t.flat ? 1.08 : 0
    const { x: w, y: tallness, z: d } = t.size
    const tall = tallness * Math.cos(tilt) + d * Math.sin(tilt)
    const around = Math.hypot(w, tallness * Math.sin(tilt) + d * Math.cos(tilt))
    const roll = tall > 5 * around ? 0.5 : 0 // ручку й олівець тримають навскіс
    const h = Math.max(tall / vh, around / (vw * camera.aspect))
    const far = h / 2 / half + around / 2
    const full = 2 * half * far
    const x = phone ? 0 : (-side / width / 2) * full * camera.aspect
    const y = (phone ? (1 - open) / 2 : 0.01) * full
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
  let coming: { t: Thing; full: Object3D } | null = null // повна модель чекає, доки річ долетить
  const uploads: Texture[] = [] // картинки віддаємо відеокарті по одній за кадр, щоб рух не смикався
  const land = (t: Thing) => {
    scene.add(t.pivot)
    t.pivot.position.copy(t.home)
    t.pivot.quaternion.copy(t.rest)
    t.held.value = 0
    lighten(t)
  }

  const point = new Vector3()
  type Tag = { el: HTMLElement; at: Vector3; w: number; h: number; x: number; y: number; placed: boolean; on: boolean | null; thread: string }
  let shown: Tag[] = []
  /** Розміри ярличків міряємо раз, коли вони з'явилися: у кожному кадрі це найдорожче. */
  const measure = () => {
    shown = []
    for (const [name, el] of options.tags) {
      const at = things.get(name)?.top ?? (options.spots[name] && new Vector3().fromArray(options.spots[name]))
      if (at && el.style.visibility !== 'hidden') shown.push({ el, at, w: el.offsetWidth, h: el.offsetHeight, x: 0, y: 0, placed: false, on: null, thread: '' })
    }
  }
  const label = (dt: number) => {
    let calm = true
    const seen: Tag[] = []
    const at: { x: number; y: number; w: number; h: number }[] = []
    for (const t of shown) {
      point.copy(t.at).project(camera)
      const p = { x: ((point.x + 1) / 2) * width, y: ((1 - point.y) / 2) * height, w: t.w, h: t.h }
      const on = inView(p, width, height)
      if (on !== t.on) t.el.classList.toggle('is-out', !on)
      if (!on) t.placed = false
      t.on = on
      if (!on) continue
      seen.push(t)
      at.push(p)
    }
    spread(at, width, 8).forEach((p, i) => {
      const t = seen[i]
      // Папірець тримається своєї речі, а коли сусіди тиснуть — переїжджає плавно.
      const [dx, dy] = [p.x - at[i].x, p.y - at[i].y]
      const k = t.placed && !still ? 1 - Math.exp(-14 * dt) : 1
      t.x += (dx - t.x) * k
      t.y += (dy - t.y) * k
      t.placed = true
      if (Math.abs(dx - t.x) + Math.abs(dy - t.y) > 0.5) calm = false
      t.el.style.transform = `translate3d(${(at[i].x + t.x).toFixed(1)}px, ${(at[i].y + t.y).toFixed(1)}px, 0) translate(-50%, -100%)`
      const thread = `${Math.max(0, Math.round(-t.y))}px`
      if (thread + Math.round(t.x) === t.thread) return // нитка та сама — стилі не чіпаємо
      t.thread = thread + Math.round(t.x)
      t.el.style.setProperty('--thread', thread)
      t.el.style.setProperty('--shift', `${Math.round(-t.x)}px`)
    })
    return calm
  }

  let could = ''
  const tell = () => {
    const can = {
      in: held ? near < 2.5 : want.zoom < closest() - 0.01,
      out: held ? near > 1.01 : want.zoom > 1.01 || stop > 0,
      near: want.zoom > 1.3,
    }
    const key = Object.values(can).join()
    if (key !== could) options.onZoom(can)
    could = key
    // Уся кімната в кадрі — палець угору-вниз гортає сторінку; зблизька — рухає кімнату.
    area.style.touchAction = stop > 0 || want.zoom > 1.01 || held ? 'none' : 'pan-y'
  }

  const setRatio = (to: number) => {
    if (to === ratio) return
    ratio = to
    forget()
    renderer.setPixelRatio(ratio)
  }
  const draw = (time: number) => {
    frame = 0
    if (closed) return
    const dt = elapsed(last, time, rested)
    const long = !rested
    rested = false
    last = time
    const follow = (from: number, to: number, rate: number, near = 0.0006) => {
      const v = still ? to : MathUtils.damp(from, to, rate, dt)
      return Math.abs(v - to) < near ? to : v
    }
    if (fly) {
      fly.t = still ? 1 : fly.t + dt / fly.seconds
      if (fly.t >= 1) {
        fly = null
        options.onFly(false)
      }
    }
    if (gripping) Object.assign(now, fence(want, GIVE))
    else {
      const to = fence(want)
      now.zoom = follow(now.zoom, to.zoom, 8)
      now.x = follow(now.x, to.x, 8, 0.004)
      now.y = follow(now.y, to.y, 8, 0.004)
    }
    peekNow.set(follow(peekNow.x, peek.x, 4), follow(peekNow.y, peek.y, 4))
    nearNow = follow(nearNow, near, 10)
    coverNow = follow(coverNow, cover, 10, 0.5)

    const c = pose()
    const yaw = MathUtils.degToRad(c.yaw - peekNow.x * 2.2)
    const pitch = MathUtils.degToRad(MathUtils.clamp(c.pitch + peekNow.y * 1.2, 1, 80))
    const target = new Vector3().fromArray(c.target)
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(distance(c)).add(target)
    camera.lookAt(target)
    camera.fov = c.fov
    camera.aspect = width / height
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
    if (uploads.length && (part === 1 || !held)) renderer.initTexture(uploads.pop()!)
    else if (coming && !uploads.length && part === 1) {
      const { t, full } = coming
      coming = null
      if (held === t) {
        t.full = full
        t.lite.visible = false
        t.pivot.add(full)
      } else free(full)
    }

    const aim = fence(want)
    const travelling = fly !== null || gripping || now.zoom !== aim.zoom || now.x !== aim.x || now.y !== aim.y || !peekNow.equals(peek)
    const moving =
      travelling ||
      nearNow !== near ||
      leaving !== null ||
      (held !== null && (part < 1 || speed !== 0 || coverNow !== cover))
    if (moving) {
      setRatio(quick)
      clearTimeout(still_)
      still_ = 0
    } else if (ratio !== sharpest && !still_) {
      still_ = window.setTimeout(() => {
        still_ = 0
        if (closed) return
        setRatio(sharpest)
        cancelAnimationFrame(frame)
        draw(performance.now())
      }, 140)
    }

    renderer.clear()
    const frozen = held !== null && part === 1 && !travelling
    if (!frozen) forget()
    if (back.uniforms.map.value) renderer.render(backdrop, flat)
    else {
      renderer.render(scene, camera)
      if (held || leaving) {
        veil.opacity = 0.9 * ease(part)
        renderer.render(curtain, flat)
      }
      if (frozen) {
        back.uniforms.map.value = new FramebufferTexture(canvas.width, canvas.height)
        renderer.copyFramebufferToTexture(back.uniforms.map.value)
      }
    }
    if (held || leaving) {
      renderer.clearDepth()
      renderer.render(hands, camera)
    }
    const calm = fly || label(dt)

    // Слабкий пристрій: краще плавно, ніж дуже чітко.
    slow = moving && long && dt > 0.024 ? slow + (dt > 0.15 ? 5 : 1) : Math.max(0, slow - 1)
    if (slow > 10) {
      slow = 0
      quick = coarser(quick, dt)
    }
    if (moving || !calm || uploads.length || coming) ask()
    else rested = true
  }
  const ask = () => {
    if (frame || closed) return
    frame = requestAnimationFrame(draw)
  }

  const focus = (name: string | null, under: number, beside: number) => {
    if (name) {
      cover = under
      side = beside
    }
    if (!held) coverNow = cover
    const next = name ? (things.get(name) ?? null) : null
    if (next === held) return ask()
    uploads.length = 0
    if (coming) free(coming.full) // повна модель попередньої речі вже не потрібна
    coming = null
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
            const box = new Box3().setFromObject(full)
            const k = next.size.length() / box.getSize(new Vector3()).length() // дрібне в кімнаті лежить трохи більшим
            full.scale.multiplyScalar(k)
            full.position.sub(box.getCenter(new Vector3())).multiplyScalar(k)
            full.traverse((o) => {
              if (o instanceof Mesh) for (const value of Object.values(o.material as Material)) if (value instanceof Texture) uploads.push(value)
            })
            coming = { t: next, full }
            ask()
          },
          () => undefined, // лишається полегшена
        )
      }
    }
    tell()
    ask()
  }
  const turn = (around: number, up: number) => {
    if (held) {
      spin += around
      lean = MathUtils.clamp(lean + up, -1.3, 1.3)
      speed = 0
    } else want = fence({ ...want, x: want.x + (around * half().x * 1.4) / want.zoom, y: want.y - (up * half().y) / want.zoom })
    ask()
  }

  // --- миша й палець: кімната їде за пальцем, два пальці наближають, річ у руках крутиться
  const canvas = renderer.domElement
  const area = host.parentElement! // разом із ярличками: тягнути кімнату можна й за них
  const local = (e: { clientX: number; clientY: number }) => {
    const r = canvas.getBoundingClientRect()
    return new Vector2(e.clientX - r.left, e.clientY - r.top)
  }
  /** Точка екрана: від −1 до 1, угору — плюс. */
  const spot = (p: Vector2) => ({ x: (p.x / width) * 2 - 1, y: 1 - (p.y / height) * 2 })
  const zoomTo = (to: number, at: Vector2, then = at) => {
    want = slide(want, MathUtils.clamp(to, gripping ? 0.75 : 1, closest()), spot(at), spot(then), half())
    if (!gripping) want = fence(want)
  }
  const zoom = (step: number) => {
    if (held) near = MathUtils.clamp(near * STEP ** step, 1, 2.6)
    else if (step < 0 && want.zoom <= 1.01) options.onOut()
    else {
      const next = want.zoom * STEP ** step
      zoomTo(next < 1.3 ? 1 : next, new Vector2(width / 2, height / 2))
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
  let grip: { far: boolean; at: number; v: Vector2 } | null = null
  let pinch: { gap: number; zoom: number; near: number } | null = null
  let tapped = 0
  const middle = () => {
    const [a, b] = [...fingers.values()]
    return { at: a.clone().add(b).multiplyScalar(0.5), gap: Math.max(20, a.distanceTo(b)) }
  }
  // Палець захоплюємо, лише коли почався рух: інакше дотик до ярличка не спрацює як натискання.
  let dragged = false
  const hold = () => {
    dragged = true
    for (const id of fingers.keys()) area.setPointerCapture(id)
  }
  const afterDrag = (e: Event) => {
    if (!dragged) return
    dragged = false
    e.stopPropagation()
    e.preventDefault()
  }
  const down = (e: PointerEvent) => {
    if (e.button !== 0 || fingers.size > 1) return
    fingers.set(e.pointerId, local(e))
    if (fingers.size === 1) {
      dragged = false
      grip = { far: false, at: e.timeStamp, v: new Vector2() }
      if (!held) want = fence(now, GIVE, 1 / GIVE) // торкнулися — кімната, що їхала, зупиняється там, де є
    }
    if (fingers.size === 2) {
      if (grip) grip.far = true
      gripping = !held
      hold()
      pinch = { gap: middle().gap, zoom: want.zoom, near }
    }
  }
  const move = (e: PointerEvent) => {
    const at = local(e)
    const before = fingers.get(e.pointerId)
    if (!before || !grip) {
      if (e.pointerType !== 'mouse' || held) return
      canvas.style.cursor = find(at, 0) ? 'pointer' : 'grab'
      if (!still) peek.set((at.x / width) * 2 - 1, (at.y / height) * 2 - 1)
      ask()
      return
    }
    if (pinch && fingers.size === 2) {
      const was = middle()
      fingers.set(e.pointerId, at)
      const mid = middle()
      const k = mid.gap / pinch.gap
      if (held) near = MathUtils.clamp(pinch.near * k, 1, 2.6)
      else zoomTo(pinch.zoom * k, was.at, mid.at)
      tell()
      ask()
      return
    }
    const d = at.clone().sub(before)
    if (!grip.far && d.length() < 6) return
    if (!grip.far) hold()
    grip.far = true
    const dt = Math.max(1, e.timeStamp - grip.at)
    grip.at = e.timeStamp
    grip.v.lerp(d.clone().divideScalar(dt), Math.min(1, dt / 40)) // пікселів за мілісекунду
    fingers.set(e.pointerId, at)
    canvas.style.cursor = 'grabbing'
    if (held) {
      turn(d.x * 0.009, d.y * 0.006)
      if (!still) speed = MathUtils.clamp(((d.x * 0.009) / dt) * 1000, -7, 7)
    } else {
      gripping = true
      const h = half()
      want = { ...want, x: want.x - (2 * d.x * h.x) / width / want.zoom, y: want.y + (2 * d.y * h.y) / height / want.zoom }
    }
    ask()
  }
  const up = (e: PointerEvent) => {
    if (!fingers.delete(e.pointerId)) return
    if (pinch) {
      pinch = null
      gripping = false
      if (!held) {
        if (want.zoom < 0.9 && stop > 0) options.onOut()
        want = fence(want.zoom < 1.05 ? { ...want, zoom: 1 } : want)
      }
      if (grip) grip.v.set(0, 0)
      tell()
      ask()
      return
    }
    if (fingers.size) return
    const tap = grip && !grip.far && e.type === 'pointerup'
    if (gripping) {
      gripping = false
      const h = half()
      const run = !still && grip && e.timeStamp - grip.at < 70 ? grip.v.clone().multiplyScalar(1000 * GLIDE) : new Vector2()
      want = fence({ ...fence(want, 1), x: want.x - (2 * run.x * h.x) / width / want.zoom, y: want.y + (2 * run.y * h.y) / height / want.zoom })
    }
    grip = null
    canvas.style.cursor = held ? 'grab' : ''
    ask()
    if (!tap || fly || e.target !== canvas) return // на ярличку спрацює сам ярличок
    const at = local(e)
    if (held) {
      ray.setFromCamera(new Vector2((at.x / width) * 2 - 1, 1 - (at.y / height) * 2), camera)
      if (part === 1 && !ray.ray.intersectsBox(new Box3().setFromObject(held.pivot))) options.onDrop()
      return
    }
    const mouse = e.pointerType === 'mouse'
    const close = mouse || stop > 0 || want.zoom > 1.7
    const t = find(at, mouse ? 6 : close ? REACH : REACH * 1.6)
    if (t) return options.onPick(t.name, close)
    // Двічі торкнулися порожнього місця: наблизити або повернути.
    if (e.timeStamp - tapped < 350) {
      if (want.zoom > 1.01) want = START
      else zoomTo(2, at)
      tell()
      ask()
      tapped = 0
    } else tapped = e.timeStamp
  }
  let wheeled = 0
  const wheel = (e: WheelEvent) => {
    const pad = e.ctrlKey || e.metaKey // щипок на тачпаді
    const zoomOut = e.deltaY > 0
    const busy = e.timeStamp - wheeled < 260
    if (!pad && !held) {
      // Кімната вже вся в кадрі або сторінку прогорнули нижче — коліщатко гортає сторінку, як завжди.
      if (zoomOut && stop === 0 && want.zoom <= 1.001 && !fly && !busy) return
      if (!zoomOut && !busy && canvas.getBoundingClientRect().top < -40) return
    }
    e.preventDefault()
    const lines = e.deltaMode === 1 ? 30 : 1
    const k = Math.exp(-MathUtils.clamp(e.deltaY * lines, -120, 120) * (pad ? 0.01 : 0.0024))
    if (held) near = MathUtils.clamp(near * k, 1, 2.6)
    else if (zoomOut && want.zoom <= 1.001) {
      if (stop > 0 && !fly && !busy) options.onOut()
    } else if (!fly) {
      const next = Math.max(1, want.zoom * k)
      if (next === 1) want = START
      else zoomTo(next, local(e))
    }
    wheeled = e.timeStamp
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
  const heard = new AbortController() // area живе довше за сцену: слухачі знімаємо самі
  const { signal } = heard
  area.addEventListener('pointerdown', down, { signal })
  area.addEventListener('pointermove', move, { signal })
  area.addEventListener('pointerup', up, { signal })
  area.addEventListener('pointercancel', up, { signal })
  area.addEventListener('click', afterDrag, { capture: true, signal })
  area.addEventListener('wheel', wheel, { passive: false, signal })
  area.addEventListener('touchstart', two, { passive: false, signal })
  area.addEventListener('touchmove', two, { passive: false, signal })
  area.addEventListener('gesturestart', no, { signal })
  canvas.addEventListener('webglcontextlost', lost)

  const resize = () => {
    if (!host.clientWidth || !host.clientHeight) return
    width = host.clientWidth
    height = host.clientHeight
    forget()
    renderer.setSize(width, height)
    want = fence(want)
    // Одразу, без порожнього кадру.
    cancelAnimationFrame(frame)
    frame = 0
    last = performance.now() - 16
    draw(performance.now())
  }
  host.append(canvas)
  /** Усе важке — до того, як кімнату покажуть: картинки у відеопам'ять, програми для місця й для рук. Інакше перший переліт смикається. */
  const warm = async () => {
    const images = new Set<Texture>()
    scene.traverse((o) => {
      if (o instanceof Mesh) for (const value of Object.values(o.material as Material)) if (value instanceof Texture) images.add(value)
    })
    let k = 0
    for (const image of images) {
      renderer.initTexture(image)
      if (++k % 6 === 0) await new Promise(requestAnimationFrame)
      if (closed) return
    }
    await renderer.compileAsync(scene, camera)
    for (const t of things.values()) hands.add(t.pivot)
    await renderer.compileAsync(hands, camera)
    for (const t of things.values()) scene.add(t.pivot)
    // Один прихований кадр з усією геометрією, навіть тією, що поза екраном.
    const culled: Object3D[] = []
    scene.traverse((o) => {
      if (o.frustumCulled) culled.push(o)
      o.frustumCulled = false
    })
    renderer.setSize(8, 8, false)
    renderer.render(scene, camera)
    for (const o of culled) o.frustumCulled = true
  }
  await warm()
  const watcher = new ResizeObserver(resize)
  watcher.observe(host)
  tell()
  resize()

  return {
    goTo: (to) => {
      if (to === stop && want.zoom === 1 && want.x === 0 && want.y === 0) return
      const from = pose()
      const flying = fly !== null
      stop = to
      want = START
      Object.assign(now, START)
      gripping = false
      fly = { ...flight(from, poseAt(stop, width / height)), t: 0 }
      if (!flying) options.onFly(true)
      tell()
      ask()
    },
    focus,
    turn,
    zoom,
    refresh: () => {
      measure()
      ask()
    },
    dispose: () => {
      closed = true
      heard.abort()
      cancelAnimationFrame(frame)
      clearTimeout(still_)
      if (coming) free(coming.full)
      watcher.disconnect()
      for (const t of things.values()) lighten(t)
      free(scene)
      free(hands)
      free(curtain)
      forget()
      free(backdrop)
      environment.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
      canvas.remove()
    },
  }
}
