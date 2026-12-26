/** Куди дивиться камера в кімнаті. 1 одиниця = 10 см; x праворуч, y вгору, z до глядача. */
import views from './views.json'

type View = { target: number[]; yaw: number; pitch: number; fov: number; /** Ширина й висота шматка кімнати, який має вміститися. */ fit: number[] }
type Stop = View & { /** Де висить назва зони, коли видно всю кімнату. */ spot?: number[]; /** Те саме для вузького екрана: телефона чи планшета сторч. */ phone: Partial<View> }
export type Zone = Stop & { title: string; things: string[] }

const zone = (view: Stop, title: string, things: string[]): Zone => ({ ...view, title, things })

/** Рівно те, що у списку до школи (27 пунктів; пляшечка й термос — один пункт). */
export const ZONES: Zone[] = [
  zone(views.all, 'Уся кімната', []),
  zone(views.write, 'Письмо', [
    'penal-kite-599-shine-k26-599-11',
    'zoshyt_kosa',
    'zoshyt_klityn',
    'obkladynky',
    'ruchka-kulkova-ultron-neo-2kh-synia-ux-150-02',
    'olivets',
    'nabir-humok-u-plastykovomu-boksi-minies-3-sht-asorti-k24-146',
    'tochylka',
    'liniyka',
  ]),
  zone(views.art, 'Творчість', [
    'album',
    'nozhytsi',
    'klei',
    'olivtsi',
    'flomastery-2549-magic-nabir-10-sht-2549-10',
    'neprolyvaika',
    'farby',
    'penzlyky',
    'plastylin',
    'doshka',
  ]),
  zone(views.shelf, 'Папки й папір', ['papka_zoshyty', 'papka_pratsia', 'papir', 'karton_bilyi', 'karton_kolir']),
  zone(views.bag, 'Рюкзак і перекус', [
    'riukzak-kite-education-karkasnyi-555-hk-2-hk26-555s-2',
    'lanchboks-dc-dc25-160',
    'termokruzhka-510-ml-myatna-k25-458-2',
    'pliashechka-dlia-vody-350-ml-hw-hw24-399',
  ]),
]

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))
const mix = (a: number, b: number, t: number) => a * (1 - t) + b * t
const mixAll = (a: number[], b: number[], t: number) => a.map((v, k) => mix(v, b[k], t))
const rad = (deg: number) => (deg * Math.PI) / 180

/** size — скільки кімнати вміщується у висоту кадру там, куди дивимося. */
export type Pose = { target: number[]; yaw: number; pitch: number; fov: number; size: number }

export const distance = (p: Pose) => p.size / 2 / Math.tan(rad(p.fov) / 2)
/** Осі екрана в кімнаті: куди веде рух праворуч і вгору. */
export const axes = ({ yaw, pitch }: Pose) => {
  const [a, b] = [rad(yaw), rad(pitch)]
  return { right: [Math.cos(a), 0, -Math.sin(a)], up: [-Math.sin(a) * Math.sin(b), Math.cos(b), -Math.cos(a) * Math.sin(b)] }
}

/** Камера біля зони: відходить так, щоб потрібний шматок кімнати вмістився в екран такої форми. aspect — ширина до висоти. */
export function poseAt(i: number, aspect: number): Pose {
  const stop = ZONES[i]
  const phone: View = { ...stop, ...stop.phone }
  const wide = clamp((aspect - 0.78) / 0.5, 0, 1)
  const [w, h] = mixAll(phone.fit, stop.fit, wide)
  return {
    target: mixAll(phone.target, stop.target, wide),
    yaw: mix(phone.yaw, stop.yaw, wide),
    pitch: mix(phone.pitch, stop.pitch, wide),
    fov: mix(phone.fov, stop.fov, wide),
    size: Math.max(h, w / aspect),
  }
}

/** Переліт навпростець: м'яко рушає, на півдорозі трохи відступає, щоб було видно, куди летить, і м'яко сідає. */
export function flight(from: Pose, to: Pose): { seconds: number; at: (t: number) => Pose } {
  const way = Math.hypot(...from.target.map((v, k) => v - to.target[k]))
  const scale = Math.sqrt(from.size * to.size)
  const effort = way / scale + Math.abs(Math.log(to.size / from.size)) + (Math.abs(to.yaw - from.yaw) + Math.abs(to.pitch - from.pitch)) / 60
  const back = Math.min(0.22, 0.25 * Math.max(0, way / Math.max(from.size, to.size) - 0.25))
  return {
    seconds: clamp(0.75 + 0.5 * effort, 0.75, 1.9),
    at: (time) => {
      if (time <= 0) return from
      if (time >= 1) return to
      const t = time * time * time * (time * (time * 6 - 15) + 10)
      return {
        target: mixAll(from.target, to.target, t),
        yaw: mix(from.yaw, to.yaw, t),
        pitch: mix(from.pitch, to.pitch, t),
        fov: mix(from.fov, to.fov, t),
        size: Math.exp(mix(Math.log(from.size), Math.log(to.size), t)) * (1 + back * Math.sin(Math.PI * t) ** 2),
      }
    },
  }
}

const SLACK = 0.09 // навіть коли все вміщується, кімнату можна трохи посунути й зазирнути збоку

/** Наскільки можна посунути кадр від місця зупинки: праворуч-ліворуч і вгору-вниз. */
export function reach(i: number, aspect: number, zoom: number): { x: number[]; y: number[] } {
  const base = poseAt(i, aspect)
  const { target, fit } = ZONES[i]
  const { right, up } = axes(base)
  const span = (axis: number[], all: number, seen: number) => {
    const off = axis.reduce((n, v, k) => n + v * (target[k] - base.target[k]), 0) // середина зони відносно кадру
    const free = Math.max(0, (Math.max(all, seen) * 1.04 - seen / zoom) / 2)
    const slack = (SLACK * seen) / zoom
    return [Math.min(0, off - free) - slack, Math.max(0, off + free) + slack]
  }
  return { x: span(right, fit[0], base.size * aspect), y: span(up, fit[1], base.size) }
}

export type Slide = { x: number; y: number; zoom: number }
/** Змінює наближення так, що місце під пальцями (at) опиняється там, де пальці тепер (to). half — пів кадру без наближення. */
export const slide = (was: Slide, zoom: number, at: { x: number; y: number }, to: { x: number; y: number }, half: { x: number; y: number }): Slide => ({
  zoom,
  x: was.x + (at.x * half.x) / was.zoom - (to.x * half.x) / zoom,
  y: was.y + (at.y * half.y) / was.zoom - (to.y * half.y) / zoom,
})

/** Скільки секунд минуло від минулого кадру. Довгі кадри рахуємо чесно: на слабкому комп'ютері переліт не має тягнутися. */
export const elapsed = (last: number, time: number, rested: boolean) => (rested ? 1 / 60 : Math.min(Math.max(0, time - last) / 1000, 0.25))

/** Кадр малювався gap секунд — у русі беремо меншу чіткість. Дуже слабкому пристрою зменшуємо одразу вдвічі. */
export function coarser(ratio: number, gap: number) {
  const floor = gap > 0.15 ? 0.5 : gap > 0.045 ? 0.75 : 1
  return Math.min(ratio, Math.max(floor, ratio * (gap > 0.15 ? 0.5 : 0.8)))
}
