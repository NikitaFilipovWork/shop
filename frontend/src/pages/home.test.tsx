/** Головна: набір «Зберіть рюкзак до школи», плитки розділів, блок про магазин. */
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { SHOP } from '../config'
import { loadCart } from '../lib/cart'
import { installFakeApi, showcase, showcaseItem } from '../test/fakeApi'
import { renderApp } from '../test/render'

const withShowcase = (data: unknown = showcase) => (u: URL) => (u.pathname === '/api/showcase' ? { body: data } : undefined)
const kit = () => screen.findByRole('region', { name: 'Зберіть рюкзак до школи' })
const buy = (el: HTMLElement) => within(el).getByRole('button', { name: /набір у кошик/ })

beforeEach(() => sessionStorage.clear())

describe('набір до школи', () => {
  it('рюкзак, пенал, пляшка, ланчбокс, канцелярія — справжні товари з сумою', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const el = await kit()
    const rows = within(el).getAllByRole('listitem')
    expect(rows.map((r) => within(r).getByRole('link').textContent)).toEqual([
      'Рюкзак Зоряний', 'Пенал Кіт', 'Пляшка Акула', 'Ланчбокс Лис', 'Фломастери 12 шт.',
    ])
    expect(within(rows[0]).getByRole('link')).toHaveAttribute('href', '/product/r1')
    expect(buy(el)).toHaveTextContent('1 510 ₴')
  })

  it('сумку-бананку з розділу рюкзаків не видаємо за рюкзак', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const el = await kit()
    expect(within(el).queryByText('Сумка-бананка')).not.toBeInTheDocument()
  })

  it('заміна й прибирання перераховують суму, прибране можна повернути', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const el = await kit()
    await userEvent.click(within(el).getByRole('button', { name: 'Замінити: Рюкзак' }))
    expect(within(el).getByRole('link', { name: 'Рюкзак Чорний' })).toBeInTheDocument()
    expect(buy(el)).toHaveTextContent('1 710 ₴')

    await userEvent.click(within(el).getByRole('button', { name: 'Прибрати: Пенал' }))
    expect(within(el).queryByRole('link', { name: 'Пенал Кіт' })).not.toBeInTheDocument()
    expect(buy(el)).toHaveTextContent('1 510 ₴')

    await userEvent.click(within(el).getByRole('button', { name: 'Додати пенал' }))
    expect(buy(el)).toHaveTextContent('1 710 ₴')
    // Один товар у розділі — замінити нема на що.
    expect(within(el).queryByRole('button', { name: 'Замінити: Пенал' })).not.toBeInTheDocument()
  })

  it('весь набір — у кошик одним натиском, вдруге не подвоюється', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const el = await kit()
    await userEvent.click(buy(el))
    expect(loadCart().map((i) => [i.variantId, i.qty, i.price, i.variantLabel])).toEqual([
      [101, 1, 1000, 'Синій'], [201, 1, 200, ''], [301, 1, 150, ''], [401, 1, 100, ''], [501, 1, 60, ''],
    ])
    expect(within(el).getByRole('link', { name: /Набір у кошику/ })).toHaveAttribute('href', '/cart')
    expect(within(el).queryByRole('button', { name: /набір у кошик/ })).not.toBeInTheDocument()

    // Замінили один предмет — додається лише він.
    await userEvent.click(within(el).getByRole('button', { name: 'Замінити: Рюкзак' }))
    await userEvent.click(buy(el))
    expect(loadCart().map((i) => [i.variantId, i.qty])).toEqual([[101, 1], [201, 1], [301, 1], [401, 1], [501, 1], [102, 1]])
  })

  it('усе прибрали — кнопка не діє й пояснює чому', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const el = await kit()
    for (const b of within(el).getAllByRole('button', { name: /^Прибрати/ })) await userEvent.click(b)
    expect(within(el).getByRole('button', { name: 'Додайте хоча б один предмет' })).toBeDisabled()
  })

  it('набір не губиться, коли покупець подивився товар і повернувся', async () => {
    installFakeApi(withShowcase())
    const first = renderApp('/')
    await userEvent.click(within(await kit()).getByRole('button', { name: 'Замінити: Рюкзак' }))
    first.unmount()
    renderApp('/')
    expect(within(await kit()).getByRole('link', { name: 'Рюкзак Чорний' })).toBeInTheDocument()
  })

  it('немає пляшок — пропонуємо термос', async () => {
    const termos = { name: 'Термоси', slug: 'termosy', count: 1, items: [showcaseItem(601, 'Термос Перлина', 500)] }
    installFakeApi(withShowcase({ categories: [...showcase.categories.filter((c) => c.slug !== 'pliashky'), termos] }))
    renderApp('/')
    expect(within(await kit()).getByRole('button', { name: 'Прибрати: Термос' })).toBeInTheDocument()
  })

  it.each([
    ['рюкзаків немає', { body: { categories: showcase.categories.slice(1) } }],
    ['магазин порожній', { body: { categories: [] } }],
    ['сервер не відповів', { status: 500, body: null }],
  ])('%s — простий заголовок і шлях у каталог', async (_name, response) => {
    installFakeApi((u) => (u.pathname === '/api/showcase' ? response : undefined))
    renderApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /Усе до школи/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'До каталогу' })).toHaveAttribute('href', '/catalog')
    expect(screen.queryByRole('region', { name: 'Зберіть рюкзак до школи' })).not.toBeInTheDocument()
  })

  it('сцену повертають стрілки, а реклама не заважає читачу екрана: товари лише у списку', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const scene = within(await kit()).getByRole('group', { name: /Набір на столі/ })
    scene.focus()
    await userEvent.keyboard('{ArrowRight}{ArrowRight}')
    await waitFor(() => expect(scene.style.getPropertyValue('--ry')).toBe('16deg'))
    await userEvent.keyboard('{Home}')
    await waitFor(() => expect(scene.style.getPropertyValue('--ry')).toBe('0deg'))
    expect(within(scene).queryAllByRole('link')).toEqual([])
  })

  it('з клавіатури: після прибирання, повернення й покупки фокус лишається на місці', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const el = await kit()
    within(el).getByRole('button', { name: 'Прибрати: Пенал' }).focus()
    await userEvent.keyboard('{Enter}')
    expect(within(el).getByRole('button', { name: 'Додати пенал' })).toHaveFocus()
    await userEvent.keyboard('{Enter}')
    expect(within(el).getByRole('button', { name: 'Прибрати: Пенал' })).toHaveFocus()
    buy(el).focus()
    await userEvent.keyboard('{Enter}')
    expect(within(el).getByRole('link', { name: /Набір у кошику/ })).toHaveFocus()
  })

  it('палець угору чи вниз гортає сторінку й не нахиляє сцену', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const scene = within(await kit()).getByRole('group', { name: /Набір на столі/ })
    scene.setPointerCapture = () => undefined
    const at = (clientX: number, clientY: number) => ({ pointerType: 'touch', pointerId: 1, button: 0, clientX, clientY })
    fireEvent.pointerDown(scene, at(100, 100))
    fireEvent.pointerMove(scene, at(102, 60))
    expect(scene.style.getPropertyValue('--rx')).toBe('')
    fireEvent.pointerMove(scene, at(160, 60))
    expect(scene.style.getPropertyValue('--rx')).toBe('0deg')
    expect(parseFloat(scene.style.getPropertyValue('--ry'))).toBeGreaterThan(3)
  })
})

describe('решта головної', () => {
  it('плитки розділів: назва, кількість, посилання', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const tiles = await screen.findByRole('region', { name: 'Розділи магазину' })
    expect(within(tiles).getByRole('link', { name: 'Рюкзаки 3 товари' })).toHaveAttribute('href', '/catalog/riukzaky')
    expect(within(tiles).getAllByRole('link')).toHaveLength(showcase.categories.length)
  })

  it('про магазин: адреса, телефон, графік і відправка — з налаштувань', async () => {
    installFakeApi(withShowcase())
    renderApp('/')
    const about = await screen.findByRole('region', { name: 'Наш магазин' })
    expect(about).toHaveTextContent(SHOP.pickupAddress)
    expect(about).toHaveTextContent(SHOP.hours)
    expect(about).toHaveTextContent(SHOP.shipping)
    expect(within(about).getByRole('link', { name: SHOP.phone })).toHaveAttribute('href', SHOP.phoneHref)
  })

  it('поки дані вантажаться, місце під меню вже є, а блоки нижче не з’являються й не стрибають', async () => {
    installFakeApi(withShowcase())
    const { container } = renderApp('/')
    expect(container.querySelector('.header__nav')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Популярні товари' })).not.toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Популярні товари' })).toBeInTheDocument()
  })
})
