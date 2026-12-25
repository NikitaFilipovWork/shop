/** Куди дивиться камера в кімнаті. 1 одиниця = 10 см; x праворуч, y вгору, z до глядача. */
import views from './views.json'

type View = { target: number[]; yaw: number; pitch: number; fit: number[]; narrow: number[] }
export type Zone = View & { title: string; goods: string[] }

const zone = (view: View, title: string, goods: string[]): Zone => ({ ...view, title, goods })

export const ZONES: Zone[] = [
  zone(views.all, 'Уся кімната', []),
  zone(views.write, 'Письмо', [
    'penal-kite-599-shine-k26-599-11',
    'taimer-mekhanichnyi-cute-cats-k24-171-1',
    'flomastery-2549-magic-nabir-10-sht-2549-10',
    'ruchka-kulkova-ultron-neo-2kh-synia-ux-150-02',
    'ruchka-heleva-pyshy-styrai-shift-synia-ag1095-02-a',
    'sterzhen-helevyi-pyshy-styrai-1096-0-5mm-129-mm-synii-agr1096-02-a',
    'nabir-humok-u-plastykovomu-boksi-minies-3-sht-asorti-k24-146',
  ]),
  zone(views.eat, 'Перекус', [
    'lanchboks-dc-dc25-160',
    'termokruzhka-510-ml-myatna-k25-458-2',
    'pliashechka-dlia-vody-350-ml-hw-hw24-399',
    'nastilnyi-konteiner-dlia-smittia-kruhlyi-chornyi-2131-01-a',
  ]),
  zone(views.shelf, 'Папки', [
    'portfel-na-blyskavtsi-1-viddil-a3-hk-hk24-411',
    'papka-na-2-kh-kiltsakh-25mm-synia-1207-02-a',
    'papka-shvydkozshyvach-a4-zelena-1304-05-a',
    'dysplei-knyha-a4-20-failiv-bc-bc25-249',
  ]),
  zone(views.bags, 'Рюкзак і сумки', [
    'riukzak-kite-education-karkasnyi-555-hk-2-hk26-555s-2',
    'sumka-dlia-lanchu-2707-3-k26-2707-3',
    'beidzh-slaider-v-komplekti-gf-gf25-450',
    'brelok-pidviska-3002-16-k26-3002-16',
  ]),
]

export const FOV = 30
const HALF = Math.tan((FOV * Math.PI) / 360)
const REST = 0.18 // частина шляху біля зупинки, де камера стоїть

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))
const mix = (a: number, b: number, t: number) => a + (b - a) * t

/** Відстань, з якої потрібний шматок кімнати вміщується в екран такої форми. */
function reach({ fit, narrow }: View, aspect: number): number {
  const wide = clamp((aspect - 0.75) / 0.65, 0, 1)
  const need = ([w, h]: number[]) => Math.max(h, w / aspect) / 2 / HALF
  return mix(need(narrow), need(fit), wide)
}

export type Camera = { target: number[]; yaw: number; pitch: number; distance: number }

/** progress: 0 — перша зупинка, 1 — друга…; aspect — ширина екрана до висоти. */
export function cameraAt(progress: number, aspect: number): Camera {
  const p = clamp(progress, 0, ZONES.length - 1)
  const i = Math.min(Math.floor(p), ZONES.length - 2)
  const s = clamp((p - i - REST) / (1 - 2 * REST), 0, 1)
  const t = s * s * (3 - 2 * s)
  const [a, b] = [ZONES[i], ZONES[i + 1]]
  return {
    target: a.target.map((v, k) => mix(v, b.target[k], t)),
    yaw: mix(a.yaw, b.yaw, t),
    pitch: mix(a.pitch, b.pitch, t),
    distance: mix(reach(a, aspect), reach(b, aspect), t),
  }
}
