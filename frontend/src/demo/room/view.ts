/** Куди дивиться камера в кімнаті. 1 одиниця = 10 см; x праворуч, y вгору, z до глядача. */
import views from './views.json'

type View = { target: number[]; yaw: number; pitch: number; fov: number; /** Ширина й висота шматка кімнати, який має вміститися. */ fit: number[] }
type Stop = View & { /** Де висить назва зупинки, коли видно всю кімнату. */ spot?: number[]; /** Те саме для телефона, який тримають сторч. */ phone: Partial<View> }
export type Zone = Stop & { title: string; things: string[] }

const zone = (view: Stop, title: string, things: string[]): Zone => ({ ...view, title, things })

export const ZONES: Zone[] = [
  zone(views.all, 'Уся кімната', []),
  zone(views.write, 'Письмо', [
    'penal-kite-599-shine-k26-599-11',
    'olivets',
    'zoshyt_kosa',
    'ruchka-kulkova-ultron-neo-2kh-synia-ux-150-02',
    'ruchka-heleva-pyshy-styrai-shift-synia-ag1095-02-a',
    'sterzhen-helevyi-pyshy-styrai-1096-0-5mm-129-mm-synii-agr1096-02-a',
    'zoshyt_klityn',
    'obkladynky',
    'liniyka',
    'tochylka',
    'nabir-humok-u-plastykovomu-boksi-minies-3-sht-asorti-k24-146',
    'taimer-mekhanichnyi-cute-cats-k24-171-1',
    'nastilnyi-konteiner-dlia-smittia-kruhlyi-chornyi-2131-01-a',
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
  zone(views.shelf, 'Папки й папір', [
    'papka-na-2-kh-kiltsakh-25mm-synia-1207-02-a',
    'papka-shvydkozshyvach-a4-zelena-1304-05-a',
    'dysplei-knyha-a4-20-failiv-bc-bc25-249',
    'papka_zoshyty',
    'papka_pratsia',
    'papir',
    'karton_bilyi',
    'karton_kolir',
  ]),
  zone(views.bag, 'Рюкзак і перекус', [
    'riukzak-kite-education-karkasnyi-555-hk-2-hk26-555s-2',
    'lanchboks-dc-dc25-160',
    'termokruzhka-510-ml-myatna-k25-458-2',
    'pliashechka-dlia-vody-350-ml-hw-hw24-399',
    'sumka-dlia-lanchu-2707-3-k26-2707-3',
    'portfel-na-blyskavtsi-1-viddil-a3-hk-hk24-411',
    'beidzh-slaider-v-komplekti-gf-gf25-450',
    'brelok-pidviska-3002-16-k26-3002-16',
  ]),
]

const REST = 0.18 // частина шляху біля зупинки, де камера стоїть

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))
const mix = (a: number, b: number, t: number) => a * (1 - t) + b * t
const mixAll = (a: number[], b: number[], t: number) => a.map((v, k) => mix(v, b[k], t))

export type Camera = { target: number[]; yaw: number; pitch: number; fov: number; distance: number }

/** Камера біля зупинки: відходить так, щоб потрібний шматок кімнати вмістився в екран такої форми. */
function stand(stop: Stop, aspect: number): Camera {
  const phone: View = { ...stop, ...stop.phone }
  const wide = clamp((aspect - 0.7) / 0.55, 0, 1)
  const fov = mix(phone.fov, stop.fov, wide)
  const [w, h] = mixAll(phone.fit, stop.fit, wide)
  return {
    target: mixAll(phone.target, stop.target, wide),
    yaw: mix(phone.yaw, stop.yaw, wide),
    pitch: mix(phone.pitch, stop.pitch, wide),
    fov,
    distance: Math.max(h, w / aspect) / 2 / Math.tan((fov * Math.PI) / 360),
  }
}

/** progress: 0 — перша зупинка, 1 — друга…; aspect — ширина екрана до висоти. */
export function cameraAt(progress: number, aspect: number): Camera {
  const p = clamp(progress, 0, ZONES.length - 1)
  const i = Math.min(Math.floor(p), ZONES.length - 2)
  const s = clamp((p - i - REST) / (1 - 2 * REST), 0, 1)
  const t = s * s * (3 - 2 * s)
  const [a, b] = [stand(ZONES[i], aspect), stand(ZONES[i + 1], aspect)]
  return {
    target: mixAll(a.target, b.target, t),
    yaw: mix(a.yaw, b.yaw, t),
    pitch: mix(a.pitch, b.pitch, t),
    fov: mix(a.fov, b.fov, t),
    distance: mix(a.distance, b.distance, t),
  }
}
