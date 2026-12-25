/** Товар, який можна крутити: кадри 360°, 3D-модель, а без них — звичайна галерея. */
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { backpack, backpackDetail, installFakeApi } from '../test/fakeApi'
import { renderApp } from '../test/render'

const scene = vi.hoisted(() => ({ turn: vi.fn(), zoom: vi.fn(), reset: vi.fn(), dispose: vi.fn() }))
const openModel = vi.hoisted(() => vi.fn())
vi.mock('../lib/modelScene', () => ({ openModel }))

let requested: string[] = []
beforeEach(() => {
  requested = []
  openModel.mockReset().mockResolvedValue(scene)
  Object.values(scene).forEach((f) => f.mockReset())
  vi.stubGlobal(
    'Image',
    class {
      onload: (() => void) | null = null
      onerror: (() => void) | null = null
      set src(url: string) {
        requested.push(url)
        queueMicrotask(() => (url.includes('broken') ? this.onerror?.() : this.onload?.()))
      }
    },
  )
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const frames = Array.from({ length: 24 }, (_, i) => `/media/products/1/f${i}.webp`)
const photo = { url: '/media/products/1/photo.webp', variant_id: null }
const open = async (over: object) => {
  installFakeApi((u) => (u.pathname === '/api/products/riukzak-kite' ? { body: { ...backpackDetail, images: [photo], ...over } } : undefined))
  renderApp('/product/riukzak-kite')
  return screen.findByRole('img', { name: backpackDetail.name })
}
const openSpin = async (over: object) => {
  installFakeApi((u) => (u.pathname === '/api/products/riukzak-kite' ? { body: { ...backpackDetail, images: [photo], spin: frames, ...over } } : undefined))
  renderApp('/product/riukzak-kite')
  await screen.findByRole('slider', { name: /Оберт товару/ })
  return firstFrame()
}
const firstFrame = () => within(spin()).getByRole('presentation', { hidden: true })
const spin = () => screen.getByRole('slider', { name: /Оберт товару/ })
const shown = () => within(spin()).getByRole('presentation', { hidden: true }).getAttribute('src')
const startSpin = async (over: object = {}) => {
  fireEvent.load(await openSpin(over))
  await waitFor(() => expect(requested).toHaveLength(24))
}
const at = (clientX: number, clientY = 100) => ({ pointerId: 1, button: 0, pointerType: 'mouse', clientX, clientY })
const drag = (from: number, to: number) => {
  const el = spin()
  el.setPointerCapture = () => undefined
  el.getBoundingClientRect = () => ({ width: 480, height: 480 }) as DOMRect
  fireEvent.pointerDown(el, at(from))
  fireEvent.pointerMove(el, at(to))
}

describe('кадри 360°', () => {
  it('стоять першими, а решта кадрів вантажиться лише після першого', async () => {
    const main = await openSpin({})
    expect(requested).toEqual([])
    fireEvent.load(main)
    await waitFor(() => expect(new Set(requested)).toEqual(new Set(frames)))
  })

  it('мишею: праворуч — уперед по колу, повний оберт повертає на початок', async () => {
    await startSpin()
    expect(shown()).toBe(frames[0])
    drag(100, 220) // чверть ширини — чверть оберту
    expect(shown()).toBe(frames[6])
    fireEvent.pointerMove(spin(), at(80))
    expect(shown()).toBe(frames[23])
    fireEvent.pointerMove(spin(), at(580))
    expect(shown()).toBe(frames[0])
  })

  it('стрілками: крок — один кадр, Home — початок; диктор чує градуси', async () => {
    await startSpin()
    spin().focus()
    await userEvent.keyboard('{ArrowRight}{ArrowRight}')
    expect(shown()).toBe(frames[2])
    expect(spin()).toHaveAttribute('aria-valuetext', '30°')
    await userEvent.keyboard('{Home}{ArrowLeft}')
    expect(shown()).toBe(frames[23])
  })

  it('інерція легка: різкий рух докручує не більш як на чверть оберту, а після зупинки не крутиться само', async () => {
    const pending: FrameRequestCallback[] = []
    vi.stubGlobal('requestAnimationFrame', (f: FrameRequestCallback) => pending.push(f))
    const settle = () =>
      act(() => {
        for (let i = 0; i < 500 && pending.length; i++) pending.shift()!(0)
      })
    await startSpin()
    const now = vi.spyOn(performance, 'now').mockReturnValue(1000)
    drag(100, 340) // півоберту одним рухом
    fireEvent.pointerUp(spin(), at(340))
    settle()
    const degrees = Number(spin().getAttribute('aria-valuenow'))
    expect(degrees).toBeGreaterThan(180)
    expect(degrees).toBeLessThanOrEqual(270)

    drag(100, 160)
    const held = shown()
    now.mockReturnValue(2000) // потримали й відпустили
    fireEvent.pointerUp(spin(), at(160))
    settle()
    expect(shown()).toBe(held)
    now.mockRestore()
  })

  it('збільшення має межі, підказка зникає після першого руху', async () => {
    await startSpin()
    expect(screen.getByText(/Потягніть/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Зменшити' })).toBeDisabled()
    const plus = screen.getByRole('button', { name: 'Збільшити' })
    while (!plus.hasAttribute('disabled')) await userEvent.click(plus)
    expect(within(spin()).getByRole('presentation', { hidden: true }).style.transform).toContain('scale(3)')
    drag(100, 200)
    expect(screen.queryByText(/Потягніть/)).not.toBeInTheDocument()
  })

  it('кадр, що не завантажився, замінює сусідній', async () => {
    const some = frames.map((f, i) => (i === 1 ? '/media/broken.webp' : f))
    await startSpin({ spin: some })
    spin().focus()
    await userEvent.keyboard('{ArrowRight}')
    expect([frames[0], frames[2]]).toContain(shown())
  })

  it('далі в тій самій галереї — фото; купити можна не виходячи з оберту', async () => {
    await startSpin()
    await userEvent.click(screen.getAllByRole('button', { name: 'Купити' })[0])
    expect(await screen.findByText(/Додано в кошик/)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: `${backpackDetail.name}` })).toHaveAttribute('src', photo.url)
    await userEvent.click(screen.getByRole('button', { name: 'Фото 1 з 1' })) // крапка на телефоні
    expect(spin()).toBeInTheDocument()
  })
})

describe('3D-модель', () => {
  const model = '/media/products/1/a.glb'
  const second = { url: '/media/products/1/second.webp', variant_id: null }
  const dot = (name: string) => screen.getByRole('button', { name })
  const openModelPage = async (images: object[]) => {
    installFakeApi((u) => (u.pathname === '/api/products/riukzak-kite' ? { body: { ...backpackDetail, images, model } } : undefined))
    const page = renderApp('/product/riukzak-kite')
    await screen.findByRole('group', { name: /3D-модель/ })
    return page
  }

  it('стоїть першою і відкривається сама, щойно показалося перше фото; далі йдуть фото', async () => {
    const { container } = await openModelPage([photo, second])
    const poster = container.querySelector('.turn__poster')!
    expect(poster).toHaveAttribute('src', photo.url)
    expect(openModel).not.toHaveBeenCalled()
    fireEvent.load(poster)
    await waitFor(() => expect(openModel).toHaveBeenCalledWith(expect.anything(), model, expect.anything()))
    await waitFor(() => expect(container.querySelector('.turn__poster')).toBeNull()) // фото-заставку змінила модель
    const items = [...container.querySelectorAll('.gallery__item')]
    expect(within(items[0] as HTMLElement).getByRole('group', { name: /3D-модель/ })).toBeInTheDocument()
    expect(items.slice(1).map((i) => i.querySelector('img')?.getAttribute('src'))).toEqual([photo.url, second.url])

    expect(dot('3D-модель')).toHaveAttribute('aria-current', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Наступне фото' }))
    expect(dot('Фото 1 з 2')).toHaveAttribute('aria-current', 'true')
  })

  it.each([{ saveData: true }, { effectiveType: '3g' }])('повільний інтернет чи економія трафіку (%o): модель — на прохання', async (connection) => {
    vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { connection }))
    const { container } = await openModelPage([photo])
    fireEvent.load(container.querySelector('.turn__poster')!)
    const show = await screen.findByRole('button', { name: 'Показати в 3D' })
    expect(openModel).not.toHaveBeenCalled()
    await userEvent.click(show)
    await waitFor(() => expect(openModel).toHaveBeenCalled())
  })

  it('стрілки повертають, кнопки наближають', async () => {
    const { container } = await openModelPage([photo])
    fireEvent.load(container.querySelector('.turn__poster')!)
    const stage = await screen.findByRole('group', { name: /3D-модель/ })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Збільшити' })).toBeEnabled())
    stage.focus()
    await userEvent.keyboard('{ArrowRight}{ArrowUp}{Home}')
    expect(scene.turn).toHaveBeenCalledTimes(2)
    expect(scene.reset).toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Збільшити' }))
    expect(scene.zoom).toHaveBeenCalled()
  })

  it('не відкрилася — фото лишається на місці, пояснюємо чому', async () => {
    openModel.mockRejectedValue(new Error('WebGL'))
    const { container } = await openModelPage([photo])
    fireEvent.load(container.querySelector('.turn__poster')!)
    expect(await screen.findByText(/Не вдалося показати 3D-модель/)).toBeInTheDocument()
    expect(container.querySelector('.turn__poster')).toHaveAttribute('src', photo.url)
  })
})

describe('без кадрів і моделі', () => {
  it('звичайна галерея: жодних слів про 3D чи 360°, фото злегка нахиляється за курсором', async () => {
    const main = await open({})
    fireEvent.load(main)
    expect(screen.queryByText(/360|3D/)).not.toBeInTheDocument()
    expect(requested).toEqual([])
    const box = main.parentElement!
    box.getBoundingClientRect = () => ({ left: 0, top: 0, width: 400, height: 400 }) as DOMRect
    fireEvent.pointerMove(box, { pointerType: 'mouse', clientX: 400, clientY: 200 })
    expect(box.style.getPropertyValue('--tilt-y')).toBe('5deg')
    fireEvent.pointerLeave(box)
    expect(box.style.getPropertyValue('--tilt-y')).toBe('0deg')
    fireEvent.pointerMove(box, { pointerType: 'touch', clientX: 0, clientY: 200 })
    expect(box.style.getPropertyValue('--tilt-y')).toBe('0deg')
  })
})

describe('перегляд моделі для адмінки', () => {
  it('відкриває лише файли моделей нашого магазину', async () => {
    installFakeApi()
    const good = `/media/products/7/${'a'.repeat(32)}.glb`
    const { unmount } = renderApp(`/3d-preview?model=${encodeURIComponent(good)}`)
    await waitFor(() => expect(openModel).toHaveBeenCalledWith(expect.anything(), good, expect.anything()))
    unmount()
    openModel.mockClear()
    renderApp(`/3d-preview?model=${encodeURIComponent('https://example.com/a.glb')}`)
    expect(await screen.findByText('Модель не знайдено')).toBeInTheDocument()
    expect(openModel).not.toHaveBeenCalled()
  })
})

describe('пробний товар на тестовому сайті', () => {
  it('модель, побудована за фото, є на сторінці свого товару — лише на тестовому сайті', async () => {
    const slug = 'riukzak-kite-education-karkasnyi-555-hk-2-hk26-555s-2'
    const show = () => {
      installFakeApi((u) => (u.pathname === `/api/products/${slug}` ? { body: { ...backpackDetail, slug, images: [photo] } } : undefined))
      return renderApp(`/product/${slug}`)
    }
    const real = show()
    await screen.findByRole('img', { name: backpackDetail.name })
    await act(() => new Promise((r) => setTimeout(r, 50)))
    expect(screen.queryByRole('button', { name: '3D-модель' })).not.toBeInTheDocument()
    real.unmount()

    vi.stubEnv('VITE_DEMO', '1')
    await import('../demo/models') // щоб перше завантаження файла не з'їло час очікування на повільному сервері
    // Модель приїздить пізніше за фото: стрічка на телефоні має повернутися до неї, а не лишитися на фото.
    const scrolled = vi.fn()
    Element.prototype.scrollTo = scrolled as never
    const { container } = show()
    expect(await screen.findByRole('button', { name: '3D-модель' })).toHaveAttribute('aria-current', 'true')
    await waitFor(() => expect(scrolled).toHaveBeenLastCalledWith(expect.objectContaining({ left: 0 })))
    delete (Element.prototype as { scrollTo?: unknown }).scrollTo
    fireEvent.load(container.querySelector('.turn__poster')!)
    await waitFor(() => expect(openModel.mock.lastCall?.[1]).toContain(slug))
    expect(screen.getByRole('link', { name: 'Усі товари у 3D' })).toHaveAttribute('href', '/demo-3d')
  })

  it('на сторінці «Товари у 3D» зібрані лише товари, що мають модель', async () => {
    vi.stubEnv('VITE_DEMO', '1')
    const item = (id: number, slug: string, name: string) => ({ ...backpack, id, slug, name })
    const items = [item(1, 'penal-kite-599-shine-k26-599-11', 'Пенал Shine'), item(2, 'bez-modeli', 'Без моделі'), item(3, 'pliashechka-dlia-vody-350-ml-hw-hw24-399', 'Пляшечка HW')]
    installFakeApi((u) => (u.pathname === '/api/products' && u.searchParams.get('page_size') === '60' ? { body: { items, total: 3, page: 1, page_size: 60 } } : undefined))
    renderApp('/demo-3d')
    expect(await screen.findByRole('heading', { level: 1, name: 'Товари у 3D' })).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: 'Пенал Shine' })).toHaveAttribute('href', expect.stringContaining('/product/penal-kite-599-shine-k26-599-11'))
    expect(screen.getByRole('link', { name: 'Пляшечка HW' })).toBeInTheDocument()
    expect(screen.queryByText('Без моделі')).not.toBeInTheDocument()
  })

  it('є лише на тестовому сайті й чесно каже, що це не товар', async () => {
    vi.stubEnv('VITE_DEMO', '1')
    installFakeApi()
    renderApp('/demo-3d')
    expect(await screen.findByText(/не товар магазину/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Покрутити 360°' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '3D-модель' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Купити' })).not.toBeInTheDocument()
  })

  it('на справжньому сайті такої сторінки немає', async () => {
    installFakeApi()
    renderApp('/demo-3d')
    expect(await screen.findByRole('heading', { level: 1, name: /не знайдено/i })).toBeInTheDocument()
    await act(async () => undefined)
  })
})
