/// <reference types="node" />
/** Кімната школяра: камера перелітає між зонами, кожну річ можна взяти, роздивитися й купити. */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { MathUtils, PerspectiveCamera, Vector3 } from 'three'
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { backpack, categories, installFakeApi } from '../../test/fakeApi'
import { renderApp } from '../../test/render'
import { demoModel } from '../models'
import { inView, spread } from './labels'
import room from './room.json'
import { SOON } from './things'
import { ZONES, coarser, distance, elapsed, flight, poseAt, reach, slide, type Pose } from './view'

const scene = vi.hoisted(() => ({ goTo: vi.fn(), focus: vi.fn(), turn: vi.fn(), zoom: vi.fn(), refresh: vi.fn(), dispose: vi.fn() }))
const openRoom = vi.hoisted(() => vi.fn())
vi.mock('./roomScene', () => ({ openRoom }))

const PENAL = 'penal-kite-599-shine-k26-599-11'
const BAG = 'riukzak-kite-education-karkasnyi-555-hk-2-hk26-555s-2'
const LUNCH = 'lanchboks-dc-dc25-160'
const items = [
  { ...backpack, id: 1, slug: PENAL, name: 'Пенал Shine', price: 540, old_price: null, stock: 1, colors: [], variant_id: 71 },
  { ...backpack, id: 2, slug: BAG, name: 'Рюкзак HK', price: 3510, old_price: null, in_stock: false, stock: 0, colors: [], variant_id: 72 },
  { ...backpack, id: 3, slug: LUNCH, name: 'Ланчбокс DC', price: 185, old_price: null, stock: 22, colors: [], variant_id: 73 },
  { ...backpack, id: 4, slug: 'ne-v-kimnati', name: 'Не в кімнаті' },
]
type Options = { onPick: (slug: string, near: boolean) => void; onFly: (flying: boolean) => void; onProgress: (part: number) => void; onZoom: (zoom: { in: boolean; out: boolean; near: boolean }) => void; onOut: () => void; onDrop: () => void; onLost: () => void }
const options = () => openRoom.mock.lastCall![1] as Options

const open = async (sections = categories) => {
  installFakeApi((u) => {
    if (u.pathname === '/api/categories') return { body: sections }
    if (u.pathname !== '/api/products') return undefined
    if (u.searchParams.get('page_size') === '60') return { body: { items, total: 4, page: 1, page_size: 60 } }
    return { body: { items: [{ ...backpack, price: 2100 }], total: 7, page: 1, page_size: 1 } } // найдешевший у розділі
  })
  const view = renderApp('/kimnata')
  await screen.findByRole('heading', { level: 1, name: 'Кімната школяра' }, { timeout: 5000 })
  return view
}

beforeEach(async () => {
  vi.stubEnv('VITE_DEMO', '1')
  openRoom.mockReset().mockResolvedValue(scene)
  Object.values(scene).forEach((f) => f.mockReset())
  await import('./RoomPage')
})
afterEach(() => {
  vi.unstubAllEnvs()
  Reflect.deleteProperty(navigator, 'connection')
})

describe('повільний пристрій', () => {
  it('переліт триває стільки ж секунд, а не стільки ж кадрів', () => {
    expect(elapsed(1000, 1016, false)).toBeCloseTo(0.016)
    expect(elapsed(1000, 1150, false)).toBeCloseTo(0.15) // довгий кадр рахуємо повністю
    expect(elapsed(1000, 3000, false)).toBeLessThanOrEqual(0.25) // та не перестрибуємо все одразу
    expect(elapsed(1000, 90000, true)).toBeCloseTo(0.016) // після спокою — м'який початок
  })
  it('що довший кадр, то швидше картинка стає простішою, але не нижче межі', () => {
    expect(coarser(1.5, 0.03)).toBeCloseTo(1.2)
    expect(coarser(1.05, 0.03)).toBe(1)
    expect(coarser(1, 0.06)).toBeCloseTo(0.8)
    expect(coarser(1, 0.3)).toBe(0.5)
    expect(coarser(0.5, 0.3)).toBe(0.5)
  })
})

describe('камера', () => {
  const looks = [390 / 600, 360 / 520, 768 / 860, 792 / 620, 1360 / 800, 2300 / 960] // форма кімнати на екрані: телефони, планшети, ноутбук, великий екран

  it('перелітає навпростець: рушає й сідає м’яко, не заїжджаючи в інші зони', () => {
    for (const aspect of [390 / 600, 1360 / 800]) {
      const [from, to] = [poseAt(0, aspect), poseAt(4, aspect)]
      const fly = flight(from, to)
      expect(fly.at(0)).toEqual(from)
      expect(fly.at(1)).toEqual(to)
      expect(fly.seconds).toBeGreaterThan(0.8)
      expect(fly.seconds).toBeLessThan(2.2)
      const eye = (p: Pose) => [...p.target, Math.log(p.size) * 8, p.yaw / 4, p.pitch / 4]
      const steps = Array.from({ length: 60 }, (_, k) => Math.hypot(...eye(fly.at((k + 1) / 60)).map((v, i) => v - eye(fly.at(k / 60))[i])))
      const top = Math.max(...steps)
      expect(steps[0]).toBeLessThan(top * 0.05) // без ривка на старті
      expect(steps[59]).toBeLessThan(top * 0.05) // і на фініші
      steps.slice(1).forEach((v, k) => expect(Math.abs(v - steps[k])).toBeLessThan(top * 0.16))
      const [a, b] = [from.target, to.target]
      for (let t = 0; t <= 1; t += 0.05) fly.at(t).target.forEach((v, i) => expect(v).toBeGreaterThanOrEqual(Math.min(a[i], b[i]) - 1e-6))
    }
  })

  it('далекий переліт довший за близький', () => {
    const [all, write, art] = [0, 1, 2].map((i) => poseAt(i, 1.7))
    expect(flight(write, art).seconds).toBeGreaterThan(flight(write, { ...write, yaw: write.yaw + 2 }).seconds)
    expect(flight(all, all).seconds).toBeLessThan(1)
  })

  it('кімната їде за пальцем, але не тікає з екрана', () => {
    for (const aspect of looks) {
      ZONES.forEach((_, i) => {
        const r = reach(i, aspect, 1)
        const close = reach(i, aspect, 2.5)
        expect(r.x[0]).toBeLessThanOrEqual(0)
        expect(r.x[1]).toBeGreaterThanOrEqual(0)
        expect(close.x[1] - close.x[0]).toBeGreaterThan(r.x[1] - r.x[0]) // зблизька є куди рухати
        const { size } = poseAt(i, aspect)
        expect(r.x[1] - r.x[0]).toBeLessThan(40 + size * aspect)
      })
    }
    // Телефон: уся кімната не влазить завширшки, тож край ліжка й стелажа можна підтягнути пальцем.
    const phone = reach(0, 390 / 600, 1)
    expect(phone.x[1] - phone.x[0]).toBeGreaterThan(8)
  })

  it('наближення двома пальцями: місце під пальцями лишається під пальцями', () => {
    const half = { x: 5, y: 8 }
    const was = { x: 0.4, y: -0.2, zoom: 1.2 }
    const at = { x: 0.5, y: 0.25 }
    const to = { x: 0.3, y: 0.1 }
    const now = slide(was, 2.4, at, to, half)
    expect(now.zoom).toBe(2.4)
    expect(now.x + (to.x * half.x) / 2.4).toBeCloseTo(was.x + (at.x * half.x) / 1.2)
    expect(now.y + (to.y * half.y) / 2.4).toBeCloseTo(was.y + (at.y * half.y) / 1.2)
  })

  /** Де точка кімнати опиниться на екрані: від −1 до 1 — у кадрі. */
  const onScreen = ([x, y, z]: number[], i: number, aspect: number) => {
    const c = poseAt(i, aspect)
    const camera = new PerspectiveCamera(c.fov, aspect, 0.5, 200)
    const [yaw, pitch] = [MathUtils.degToRad(c.yaw), MathUtils.degToRad(c.pitch)]
    const target = new Vector3().fromArray(c.target)
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(distance(c)).add(target)
    camera.lookAt(target)
    camera.updateMatrixWorld()
    return new Vector3(x, y, z).project(camera)
  }

  it('перший кадр показує всю кімнату на будь-якому екрані: телефон, планшет, ноутбук, великий екран', () => {
    for (const aspect of looks) {
      for (const at of Object.values(room.things)) {
        const p = onScreen(at, 0, aspect)
        expect(Math.abs(p.x)).toBeLessThan(0.97)
        expect(Math.abs(p.y)).toBeLessThan(0.9)
      }
    }
  })

  it('біля зупинки в кадрі всі її речі', () => {
    ZONES.forEach((z, i) => {
      for (const aspect of looks) {
        for (const name of z.things) {
          const p = onScreen((room.things as Record<string, number[]>)[name], i, aspect)
          expect([name, aspect, Math.max(Math.abs(p.x), Math.abs(p.y)) < 1]).toEqual([name, aspect, true])
        }
      }
    })
  })

  it('кожна річ є в обох файлах кімнати під своїм іменем, інакше її не взяти в руки', () => {
    for (const file of ['room-hi.glb', 'room-lo.glb']) {
      const glb = readFileSync(join(process.cwd(), 'src/demo/room', file))
      const { nodes } = JSON.parse(glb.toString('utf8', 20, 20 + glb.readUInt32LE(12))) as { nodes: { name?: string }[] }
      const names = new Set(nodes.map((n) => n.name))
      expect(ZONES.flatMap((z) => z.things).filter((name) => !names.has(name)), file).toEqual([])
    }
  })

  it('лежить лише те, що є у списку до школи', () => {
    const SCHOOL = [
      BAG, PENAL, 'zoshyt_kosa', 'zoshyt_klityn', 'obkladynky', 'papka_zoshyty', 'ruchka-kulkova-ultron-neo-2kh-synia-ux-150-02',
      'olivets', 'tochylka', 'nabir-humok-u-plastykovomu-boksi-minies-3-sht-asorti-k24-146', 'liniyka', 'album', 'olivtsi',
      'flomastery-2549-magic-nabir-10-sht-2549-10', 'farby', 'penzlyky', 'neprolyvaika', 'papka_pratsia', 'papir', 'karton_bilyi',
      'karton_kolir', 'plastylin', 'doshka', 'klei', 'nozhytsi', LUNCH, 'pliashechka-dlia-vody-350-ml-hw-hw24-399', 'termokruzhka-510-ml-myatna-k25-458-2',
    ]
    expect(ZONES.flatMap((z) => z.things).sort()).toEqual([...SCHOOL].sort())
  })

  it('кожна річ у кімнаті має зупинку; товар — модель, силует — назву', () => {
    const inZones = ZONES.flatMap((z) => z.things)
    expect([...inZones].sort()).toEqual(Object.keys(room.things).sort())
    for (const name of inZones) expect(demoModel(name) ?? SOON[name]?.title).toBeTruthy()
    expect(Object.keys(SOON).filter((name) => !inZones.includes(name))).toEqual([])
  })
})

describe('ярлички', () => {
  it('не закривають один одного, навіть коли речі лежать впритул', () => {
    const labels = [0, 1, 2, 3, 4, 5].map((i) => ({ x: 100 + i * 14, y: 200 + (i % 3) * 6, w: 60, h: 28 }))
    const placed = spread(labels, 390)
    placed.forEach((a, i) =>
      placed.slice(i + 1).forEach((b, k) => {
        const other = labels[i + 1 + k]
        expect(Math.abs(a.x - b.x) >= (labels[i].w + other.w) / 2 || Math.abs(a.y - b.y) >= 28).toBe(true)
      }),
    )
  })

  it('річ виїхала з кадру — її ярличок зникає, а не липне до краю', () => {
    expect(inView({ x: 200, y: 300 }, 390, 560)).toBe(true)
    expect(inView({ x: 410, y: 300 }, 390, 560)).toBe(false)
    expect(inView({ x: -15, y: 300 }, 390, 560)).toBe(false)
    expect(inView({ x: 200, y: 575 }, 390, 560)).toBe(false)
    expect(inView({ x: 200, y: -10 }, 390, 560)).toBe(false)
  })

  it('не вилазять за край екрана, а нитка лишається на речі', () => {
    const [p] = spread([{ x: 5, y: 100, w: 60, h: 28 }], 390)
    expect(p.x - 30).toBeGreaterThanOrEqual(0)
    expect(p.x + p.shift).toBe(5)
    expect(p.y + p.thread).toBe(100)
  })
})

describe('сторінка кімнати', () => {
  it('є лише на тестовому сайті, і на неї веде жовта смужка', async () => {
    const view = await open()
    expect(screen.getByRole('link', { name: 'Кімната школяра' })).toHaveAttribute('href', '/kimnata')
    view.unmount()
    vi.stubEnv('VITE_DEMO', '')
    renderApp('/kimnata')
    expect(await screen.findByRole('heading', { level: 1, name: /не знайдено/i })).toBeInTheDocument()
  })

  it('поки кімната відчиняється, на телефоні видно свою заставку, а не обрізану широку', async () => {
    const { container } = await open()
    expect(container.querySelector('picture source')).toHaveAttribute('media', '(max-aspect-ratio: 3/4)')
  })

  it('меню зон стоїть поруч із кімнатою, а не поверх неї', async () => {
    const { container } = await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    const stage = container.querySelector('.room__stage')!
    expect(stage).not.toContainElement(screen.getByRole('navigation', { name: 'Зони кімнати' }))
    expect(stage).not.toContainElement(screen.getByRole('button', { name: 'Наблизити' }))
    expect(stage).not.toContainElement(screen.getByRole('button', { name: 'Показати списком' }))
  })

  it('кнопка зони переносить камеру навпростець; цінники з’являються, коли камера стала', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    const stops = screen.getByRole('navigation', { name: 'Зони кімнати' })
    expect(within(stops).getAllByRole('button').map((b) => b.textContent)).toEqual(ZONES.map((z) => z.title))
    expect(screen.queryByRole('button', { name: /Роздивитися: Пенал Shine/ })).not.toBeInTheDocument()
    const scrolled = vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined)
    await userEvent.click(within(stops).getByRole('button', { name: 'Письмо' }))
    expect(scrolled).not.toHaveBeenCalled() // сторінка стоїть, летить лише камера
    expect(scene.goTo).toHaveBeenLastCalledWith(1)
    expect(within(stops).getByRole('button', { name: 'Письмо' })).toHaveAttribute('aria-current', 'true')
    act(() => options().onFly(true))
    expect(screen.queryByRole('button', { name: /Роздивитися: Пенал Shine/ })).not.toBeInTheDocument()
    act(() => options().onFly(false))
    expect(await screen.findByRole('button', { name: /Роздивитися: Пенал Shine.*540/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Рюкзак HK/ })).not.toBeInTheDocument()
    act(() => options().onOut())
    expect(scene.goTo).toHaveBeenLastCalledWith(0)
  })

  it('палець торкнувся дрібної речі здалеку — спершу підходимо до її зони', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(LUNCH, false))
    expect(scene.goTo).toHaveBeenLastCalledWith(4)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    act(() => options().onPick(LUNCH, true))
    expect(await screen.findByRole('dialog', { name: 'Ланчбокс DC' })).toBeInTheDocument()
  })

  it('річ можна взяти, купити й покласти назад', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(LUNCH, true))
    const card = await screen.findByRole('dialog', { name: 'Ланчбокс DC' })
    expect(scene.focus).toHaveBeenLastCalledWith(LUNCH, expect.any(Number), expect.any(Number))
    expect(within(card).getByText(/185/)).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: 'Усе про товар' })).toHaveAttribute('href', `/product/${LUNCH}`)
    await userEvent.click(within(card).getByRole('button', { name: 'Купити: Ланчбокс DC' }))
    expect(within(card).getByRole('link', { name: 'В кошику: Ланчбокс DC' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Кошик · 1/ })).toBeInTheDocument()
    fireEvent.keyDown(card, { key: 'ArrowRight' })
    expect(scene.turn).toHaveBeenCalled()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(scene.focus).toHaveBeenLastCalledWith(null, 0, 0)
  })

  it('картка підросла, коли довантажилася кнопка розділу, — річ піднімається вище', async () => {
    const grown: (() => void)[] = []
    let top = 400
    vi.stubGlobal('ResizeObserver', class {
      constructor(call: () => void) {
        grown.push(call)
      }
      observe() {}
      disconnect() {}
    })
    vi.spyOn(HTMLElement.prototype, 'offsetTop', 'get').mockImplementation(function (this: HTMLElement) {
      return this.className === 'room__card' ? top : 0
    })
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(390)
    vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(560)
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(LUNCH, true))
    await screen.findByRole('dialog', { name: 'Ланчбокс DC' })
    expect(scene.focus).toHaveBeenLastCalledWith(LUNCH, 160, 0)
    top = 320
    act(() => grown.forEach((call) => call()))
    expect(scene.focus).toHaveBeenLastCalledWith(LUNCH, 240, 0)
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('картка збоку — річ стає посередині вільного місця, а не під карткою', async () => {
    const box = (part: number, card: number) => function (this: HTMLElement) {
      return this.className === 'room__card' ? card : this.classList.contains('room__stage') ? part : 0
    }
    vi.spyOn(HTMLElement.prototype, 'offsetLeft', 'get').mockImplementation(box(236, 600))
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockImplementation(box(788, 360))
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(LUNCH, true))
    await screen.findByRole('dialog', { name: 'Ланчбокс DC' })
    expect(scene.focus).toHaveBeenLastCalledWith(LUNCH, 0, 424)
    vi.restoreAllMocks()
  })

  it('торкнулися повз річ — вона повертається на місце', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(LUNCH, true))
    await screen.findByRole('dialog', { name: 'Ланчбокс DC' })
    act(() => options().onDrop())
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('від речі можна перейти до всіх таких товарів', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(BAG, true))
    const card = await screen.findByRole('dialog', { name: 'Рюкзак HK' })
    const all = await within(card).findByRole('link', { name: /Усі рюкзаки/ })
    expect(all).toHaveAttribute('href', '/catalog/riukzaky')
    await waitFor(() => expect(all).toHaveTextContent(/7 товарів від 2.100/))
  })

  it('чого ще немає в магазині, те лежить силуетом «Скоро в продажу»', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick('farby', true))
    const card = await screen.findByRole('dialog', { name: 'Акварельні фарби' })
    expect(scene.focus).toHaveBeenLastCalledWith('farby', expect.any(Number), expect.any(Number))
    expect(within(card).getByText('Скоро в продажу')).toBeInTheDocument()
    expect(within(card).queryByRole('link')).not.toBeInTheDocument()
    expect(within(card).queryByRole('button', { name: /Купити/ })).not.toBeInTheDocument()
    await userEvent.click(within(card).getByRole('button', { name: 'Наступна річ' }))
    expect(screen.queryByRole('dialog', { name: 'Акварельні фарби' })).not.toBeInTheDocument()
  })

  it('з\'явився розділ у магазині — силует сам веде до нього', async () => {
    await open([...categories, { id: 99, name: 'Фарби', slug: 'farby', parent_id: null }])
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick('farby', true))
    const card = await screen.findByRole('dialog', { name: 'Акварельні фарби' })
    expect(await within(card).findByRole('link', { name: /Усі фарби/ })).toHaveAttribute('href', '/catalog/farby')
    expect(within(card).queryByText('Скоро в продажу')).not.toBeInTheDocument()
  })

  it('кімнату можна наблизити й віддалити кнопками та клавішами', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    const less = screen.getByRole('button', { name: 'Віддалити' })
    expect(less).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Наблизити' }))
    expect(scene.zoom).toHaveBeenLastCalledWith(1)
    expect(screen.getByRole('button', { name: 'Підійти: Письмо' })).toBeInTheDocument()
    act(() => options().onZoom({ in: true, out: true, near: true }))
    expect(less).toBeEnabled()
    expect(screen.queryByRole('button', { name: 'Підійти: Письмо' })).not.toBeInTheDocument() // зблизька назви місць заважають
    await userEvent.click(less)
    expect(scene.zoom).toHaveBeenLastCalledWith(-1)
    await userEvent.keyboard('+')
    expect(scene.zoom).toHaveBeenLastCalledWith(1)
  })

  it('пристрій забрав пам\'ять у 3D — показуємо список', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onLost())
    expect(await screen.findByRole('link', { name: 'Пенал Shine' })).toBeInTheDocument()
  })

  it('чого немає в наявності, те можна роздивитися, але не купити', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(BAG, true))
    const card = await screen.findByRole('dialog', { name: 'Рюкзак HK' })
    expect(within(card).getByText('Немає в наявності')).toBeInTheDocument()
    expect(within(card).queryByRole('button', { name: /Купити/ })).not.toBeInTheDocument()
  })

  it('купити можна й без кімнати: список завжди поруч', async () => {
    await open()
    await userEvent.click(screen.getByRole('button', { name: 'Показати списком' }))
    expect(await screen.findByRole('link', { name: 'Пенал Shine' })).toBeInTheDocument()
    expect(screen.queryByText('Не в кімнаті')).not.toBeInTheDocument()
    expect(scene.dispose).toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Показати кімнату' }))
    await waitFor(() => expect(openRoom).toHaveBeenCalledTimes(2))
  })

  it('якщо 3D не працює, показує список і каже про це', async () => {
    openRoom.mockRejectedValue(new Error('webgl'))
    await open()
    expect(await screen.findByText(/не вдалося показати кімнату/i)).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: 'Пенал Shine' })).toBeInTheDocument()
  })

  it('на повільному інтернеті спершу список, кімната — за бажанням', async () => {
    Object.defineProperty(navigator, 'connection', { value: { saveData: true }, configurable: true })
    await open()
    expect(await screen.findByRole('link', { name: 'Пенал Shine' })).toBeInTheDocument()
    expect(openRoom).not.toHaveBeenCalled()
  })
})
