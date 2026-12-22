/** Без реєстрації покупець не загубить замовлення: браузер пам'ятає його замовлення. */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { saveCart } from '../lib/cart'
import { createdOrder, installFakeApi, orderView } from '../test/fakeApi'
import { renderApp } from '../test/render'

const location = () => decodeURIComponent(screen.getByTestId('location').textContent ?? '')

async function placeOrder() {
  saveCart([
    { variantId: 11, productSlug: 'riukzak-kite', name: 'Рюкзак', variantLabel: '', price: 2399, image: null, stock: 3, qty: 1 },
  ])
  const view = renderApp('/checkout')
  await userEvent.type(await screen.findByLabelText("Ім'я та прізвище"), 'Олена Петренко')
  await userEvent.type(screen.getByLabelText('Телефон'), '0671234567')
  await userEvent.click(screen.getByRole('radio', { name: /Самовивіз/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
  await waitFor(() => expect(location()).toBe(`/order/${createdOrder.token}`))
  return view
}

describe('мої замовлення', () => {
  it('оформлене замовлення з’являється в «Мої замовлення»', async () => {
    installFakeApi()
    const { unmount } = await placeOrder()
    unmount()

    renderApp('/orders')
    const list = await screen.findByRole('list', { name: 'Замовлення' })
    const link = within(list).getByRole('link', { name: /№10001/ })
    expect(link).toHaveAttribute('href', `/order/${createdOrder.token}`)
    expect(within(list).getByText(/4\s798\s₴/)).toBeInTheDocument()
  })

  it('порожньо — підказка', async () => {
    installFakeApi()
    renderApp('/orders')
    expect(await screen.findByText(/Ви ще нічого не замовляли з цього пристрою/)).toBeInTheDocument()
  })

  it('посилання «Мої замовлення» в шапці з’являється, коли є замовлення', async () => {
    installFakeApi()
    renderApp('/')
    await screen.findByRole('navigation', { name: 'Категорії' })
    expect(screen.queryByRole('link', { name: 'Мої замовлення' })).not.toBeInTheDocument()
    localStorage.setItem('orders', JSON.stringify([{ number: '10001', token: 't', total: 1, created: '2026-12-22T10:00:00Z' }]))
    renderApp('/')
    expect((await screen.findAllByRole('link', { name: 'Мої замовлення' }))[0]).toHaveAttribute('href', '/orders')
  })
})

describe('сторінка замовлення: що далі', () => {
  it('після оплати Новою Поштою — пояснюємо наступні кроки', async () => {
    installFakeApi((u) =>
      u.pathname === `/api/orders/${createdOrder.token}` ? { body: { ...orderView, status: 'paid', payment_status: 'success' } } : undefined,
    )
    renderApp(`/order/${createdOrder.token}`)
    const next = await screen.findByRole('region', { name: 'Що далі' })
    expect(within(next).getByText(/номером накладної/i)).toBeInTheDocument()
  })

  it('самовивіз — чекати повідомлення, що зібрано', async () => {
    installFakeApi((u) =>
      u.pathname === `/api/orders/${createdOrder.token}`
        ? { body: { ...orderView, status: 'paid', payment_status: 'success', delivery: { method: 'pickup', city_name: null, warehouse_name: null } } }
        : undefined,
    )
    renderApp(`/order/${createdOrder.token}`)
    const next = await screen.findByRole('region', { name: 'Що далі' })
    expect(within(next).getByText(/зібране/i)).toBeInTheDocument()
  })
})

describe('пошук у шапці', () => {
  it('поле пошуку показує поточний запит з адреси', async () => {
    installFakeApi()
    renderApp('/catalog?q=пенал')
    expect(await screen.findByRole('searchbox', { name: 'Пошук товарів' })).toHaveValue('пенал')
  })

  it('після переходу в категорію старий запит прибирається', async () => {
    installFakeApi()
    renderApp('/catalog?q=пенал')
    const nav = await screen.findByRole('navigation', { name: 'Категорії' })
    await userEvent.click(await within(nav).findByRole('link', { name: 'Рюкзаки' }))
    expect(screen.getByRole('searchbox', { name: 'Пошук товарів' })).toHaveValue('')
  })
})

describe('підказки в пошуку', () => {
  it('під час введення показує товари з цінами; клік веде на товар', async () => {
    const api = installFakeApi()
    renderApp('/')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Пошук товарів' }), 'тер')

    const list = await screen.findByRole('listbox', { name: 'Підказки' })
    const option = await within(list).findByRole('option', { name: /Термос 350 мл/ })
    expect(option).toHaveTextContent('599 ₴')
    expect(api.productCalls().some((u) => u.searchParams.get('q') === 'тер' && u.searchParams.get('page_size') === '6')).toBe(true)

    await userEvent.click(option)
    expect(location()).toBe('/product/termos-350')
    expect(screen.queryByRole('listbox', { name: 'Підказки' })).not.toBeInTheDocument()
  })

  it('стрілки й Enter обирають підказку, Escape закриває', async () => {
    installFakeApi()
    renderApp('/')
    const box = screen.getByRole('searchbox', { name: 'Пошук товарів' })
    await userEvent.type(box, 'тер')
    await screen.findByRole('listbox', { name: 'Підказки' })

    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('listbox', { name: 'Підказки' })).not.toBeInTheDocument()
    expect(box).not.toHaveAttribute('aria-controls') // списку немає — читачу екрана нікуди вказувати

    await userEvent.type(box, 'м')
    await screen.findByRole('listbox', { name: 'Підказки' })
    await userEvent.keyboard('{ArrowDown}{ArrowDown}{Enter}') // перша підказка — категорія «Термоси», далі товари
    expect(location()).toMatch(/^\/product\//)
    expect(box).toHaveValue('') // перейшли до товару — недописаний запит більше не висить у полі
  })

  it('Enter без вибору — звичайний пошук у каталозі', async () => {
    installFakeApi()
    renderApp('/')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Пошук товарів' }), 'термос{Enter}')
    expect(location()).toBe('/catalog?q=термос')
  })
})

describe('відправлене замовлення', () => {
  it('показує ТТН з посиланням на відстеження Нової Пошти', async () => {
    installFakeApi((u) =>
      u.pathname === `/api/orders/${createdOrder.token}`
        ? { body: { ...orderView, status: 'shipped', payment_status: 'success', ttn: '20450012345678' } }
        : undefined,
    )
    renderApp(`/order/${createdOrder.token}`)
    const link = await screen.findByRole('link', { name: /20450012345678/ })
    expect(link).toHaveAttribute('href', 'https://novaposhta.ua/tracking/?cargo_number=20450012345678')
    expect(link).toHaveAttribute('target', '_blank')
  })
})

describe('неоплачене замовлення', () => {
  it('попереджає, що без оплати замовлення скасується', async () => {
    installFakeApi()
    renderApp(`/order/${createdOrder.token}`)
    const next = await screen.findByRole('region', { name: 'Що далі' })
    expect(within(next).getByText(/скасується через 3 дні/)).toBeInTheDocument()
  })
})
