/// <reference types="node" />
/** Кімната школяра: камера їде за прокруткою, кожну річ можна взяти, роздивитися й купити. */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { MathUtils, PerspectiveCamera, Vector3 } from 'three'
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { backpack, categories, installFakeApi } from '../../test/fakeApi'
import { renderApp } from '../../test/render'
import { demoModel } from '../models'
import { spread } from './labels'
import room from './room.json'
import { SOON } from './things'
import { cameraAt, ZONES } from './view'

const scene = vi.hoisted(() => ({ goTo: vi.fn(), focus: vi.fn(), turn: vi.fn(), zoom: vi.fn(), dispose: vi.fn() }))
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
type Options = { onPick: (slug: string) => void; onProgress: (part: number) => void; onZoom: (zoom: { in: boolean; out: boolean; near: boolean }) => void; onLost: () => void }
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

describe('камера', () => {
  it('біля кожної зупинки стоїть, а між ними їде плавно', () => {
    const at = (p: number) => cameraAt(p, 16 / 9)
    expect(at(1.1)).toEqual(at(1))
    expect(at(0.9)).toEqual(at(1))
    expect(at(0.5)).not.toEqual(at(0))
    expect(at(-3)).toEqual(at(0))
    expect(at(99)).toEqual(at(ZONES.length - 1))
  })

  /** Де точка кімнати опиниться на екрані: від −1 до 1 — у кадрі. */
  const onScreen = ([x, y, z]: number[], i: number, aspect: number) => {
    const c = cameraAt(i, aspect)
    const camera = new PerspectiveCamera(c.fov, aspect, 0.5, 200)
    const [yaw, pitch] = [MathUtils.degToRad(c.yaw), MathUtils.degToRad(c.pitch)]
    const target = new Vector3().fromArray(c.target)
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(c.distance).add(target)
    camera.lookAt(target)
    camera.updateMatrixWorld()
    return new Vector3(x, y, z).project(camera)
  }

  it('перший кадр показує всю кімнату на будь-якому екрані: телефон, планшет, ноутбук, великий екран', () => {
    for (const aspect of [360 / 740, 390 / 844, 768 / 1024, 1024 / 768, 1440 / 810, 2560 / 1080]) {
      for (const at of Object.values(room.things)) {
        const p = onScreen(at, 0, aspect)
        expect(Math.abs(p.x)).toBeLessThan(0.97)
        expect(Math.abs(p.y)).toBeLessThan(0.9)
      }
    }
  })

  it('біля зупинки в кадрі всі її речі', () => {
    ZONES.forEach((z, i) => {
      for (const aspect of [390 / 844, 768 / 1024, 1440 / 810]) {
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

  it('цінники видно біля тієї зупинки, де стоїть камера', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    const stops = screen.getByRole('navigation', { name: 'Зупинки в кімнаті' })
    expect(within(stops).getAllByRole('button').map((b) => b.textContent)).toEqual(ZONES.map((z) => z.title))
    expect(screen.queryByRole('button', { name: /Роздивитися: Пенал Shine/ })).not.toBeInTheDocument()
    const scrolled = vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined)
    await userEvent.click(within(stops).getByRole('button', { name: 'Письмо' }))
    expect(scrolled).toHaveBeenCalled()
    // jsdom не має розкладки: положення сторінки підставляємо самі.
    const track = document.querySelector<HTMLElement>('.room__track')!
    Object.defineProperty(track, 'offsetHeight', { value: innerHeight * ZONES.length })
    track.getBoundingClientRect = () => ({ top: -innerHeight }) as DOMRect
    fireEvent.scroll(window)
    expect(await screen.findByRole('button', { name: /Роздивитися: Пенал Shine.*540/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Рюкзак HK/ })).not.toBeInTheDocument()
    expect(scene.goTo).toHaveBeenLastCalledWith(1)
    expect(within(stops).getByRole('button', { name: 'Письмо' })).toHaveAttribute('aria-current', 'true')
  })

  it('річ можна взяти, купити й покласти назад', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(LUNCH))
    const card = await screen.findByRole('dialog', { name: 'Ланчбокс DC' })
    expect(scene.focus).toHaveBeenLastCalledWith(LUNCH)
    expect(within(card).getByText(/185/)).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: 'Усе про товар' })).toHaveAttribute('href', `/product/${LUNCH}`)
    await userEvent.click(within(card).getByRole('button', { name: 'Купити: Ланчбокс DC' }))
    expect(within(card).getByRole('link', { name: 'В кошику: Ланчбокс DC' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Кошик · 1/ })).toBeInTheDocument()
    fireEvent.keyDown(card, { key: 'ArrowRight' })
    expect(scene.turn).toHaveBeenCalled()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(scene.focus).toHaveBeenLastCalledWith(null)
  })

  it('від речі можна перейти до всіх таких товарів', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick(BAG))
    const card = await screen.findByRole('dialog', { name: 'Рюкзак HK' })
    const all = await within(card).findByRole('link', { name: /Усі рюкзаки/ })
    expect(all).toHaveAttribute('href', '/catalog/riukzaky')
    await waitFor(() => expect(all).toHaveTextContent(/7 товарів від 2.100/))
  })

  it('чого ще немає в магазині, те лежить силуетом «Скоро в продажу»', async () => {
    await open()
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick('farby'))
    const card = await screen.findByRole('dialog', { name: 'Акварельні фарби' })
    expect(scene.focus).toHaveBeenLastCalledWith('farby')
    expect(within(card).getByText('Скоро в продажу')).toBeInTheDocument()
    expect(within(card).queryByRole('link')).not.toBeInTheDocument()
    expect(within(card).queryByRole('button', { name: /Купити/ })).not.toBeInTheDocument()
    await userEvent.click(within(card).getByRole('button', { name: 'Наступна річ' }))
    expect(screen.queryByRole('dialog', { name: 'Акварельні фарби' })).not.toBeInTheDocument()
  })

  it('з\'явився розділ у магазині — силует сам веде до нього', async () => {
    await open([...categories, { id: 99, name: 'Фарби', slug: 'farby', parent_id: null }])
    await waitFor(() => expect(openRoom).toHaveBeenCalled())
    act(() => options().onPick('farby'))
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
    act(() => options().onPick(BAG))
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
