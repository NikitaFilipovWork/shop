/** Кімната школяра: камера їде за прокруткою, кожну річ можна взяти, роздивитися й купити. */
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { backpack, installFakeApi } from '../../test/fakeApi'
import { renderApp } from '../../test/render'
import { demoModel } from '../models'
import { cameraAt, ZONES } from './view'
import places from './places.json'

const scene = vi.hoisted(() => ({ goTo: vi.fn(), focus: vi.fn(), turn: vi.fn(), dispose: vi.fn() }))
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
type Options = { onPick: (slug: string) => void; onProgress: (part: number) => void }
const options = () => openRoom.mock.lastCall![1] as Options

const open = async () => {
  installFakeApi((u) => (u.pathname === '/api/products' && u.searchParams.get('page_size') === '60' ? { body: { items, total: 4, page: 1, page_size: 60 } } : undefined))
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

  it('на вузькому екрані відходить далі або бере менший шматок — потрібне завжди вміщується', () => {
    ZONES.forEach((z, i) => {
      for (const aspect of [0.5, 0.75, 1, 1.4, 2.4]) {
        const { distance } = cameraAt(i, aspect)
        const h = 2 * distance * Math.tan(Math.PI / 12)
        expect(h * aspect).toBeGreaterThanOrEqual(Math.min(z.fit[0], z.narrow[0]) - 0.01)
        expect(h).toBeGreaterThanOrEqual(Math.min(z.fit[1], z.narrow[1]) - 0.01)
      }
    })
  })

  it('кожна річ у кімнаті має місце, зупинку й модель', () => {
    const inZones = ZONES.flatMap((z) => z.goods)
    expect([...inZones].sort()).toEqual(Object.keys(places).sort())
    for (const slug of inZones) expect(demoModel(slug)).toBeTruthy()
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
