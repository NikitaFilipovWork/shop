import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { saveCart } from '../lib/cart'
import { installFakeApi } from '../test/fakeApi'
import { renderApp } from '../test/render'

const item = {
  variantId: 11,
  productSlug: 'riukzak-kite',
  name: 'Рюкзак шкільний Kite',
  variantLabel: 'Синій / 15 л',
  price: 2399,
  image: null,
  stock: 3,
  qty: 2,
}
const location = () => decodeURIComponent(screen.getByTestId('location').textContent ?? '')

async function fillContacts(phone = '067 123 45 67') {
  await userEvent.type(await screen.findByRole('textbox', { name: "Ім'я та прізвище" }), 'Олена Петренко')
  await userEvent.type(screen.getByRole('textbox', { name: 'Телефон' }), phone)
}

async function pickNovaPoshta() {
  await userEvent.click(screen.getByRole('radio', { name: /Нова Пошта/ }))
  await userEvent.type(screen.getByRole('combobox', { name: 'Місто' }), 'Київ')
  await userEvent.click(await screen.findByRole('option', { name: /Київ, Київська/ }))
  await userEvent.click(await screen.findByRole('button', { name: /Відділення №1/ }))
}

describe('оформлення замовлення', () => {
  it('порожній кошик — нічого оформлювати', async () => {
    installFakeApi()
    renderApp('/checkout')
    expect(await screen.findByText('Кошик порожній')).toBeInTheDocument()
  })

  it('показує підсумок замовлення', async () => {
    installFakeApi()
    saveCart([item])
    renderApp('/checkout')
    expect(await screen.findByText('Рюкзак шкільний Kite')).toBeInTheDocument()
    expect(screen.getByTestId('checkout-total')).toHaveTextContent('4 798 ₴')
  })

  it('Нова Пошта: місто → відділення → замовлення створено, кошик очищено', async () => {
    const api = installFakeApi()
    saveCart([item])
    renderApp('/checkout')
    await fillContacts()
    await pickNovaPoshta()
    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))

    await waitFor(() => expect(location()).toBe('/order/secret-token-123456789'))
    expect(api.orderPosts()[0].body).toEqual({
      customer: { name: 'Олена Петренко', phone: '+380671234567', email: null },
      delivery: {
        method: 'nova_poshta',
        city_ref: 'city-kyiv',
        city_name: 'Київ, Київська обл.', // сіл з однаковою назвою багато — менеджеру потрібна область
        warehouse_ref: 'wh-1',
        warehouse_name: 'Відділення №1: вул. Пирогівський шлях, 135',
      },
      payment_method: 'online',
      comment: '',
      items: [{ variant_id: 11, qty: 2 }],
    })
    expect(await screen.findByRole('heading', { name: 'Замовлення №10001 прийнято' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Кошик · 0/ })).toBeInTheDocument()
  })

  it('після вибору відділення видно лише його, а список можна відкрити знову', async () => {
    installFakeApi()
    saveCart([item])
    renderApp('/checkout')
    await screen.findByRole('radio', { name: /Нова Пошта/ })
    await pickNovaPoshta()

    expect(screen.getByText(/Відділення №1/)).toBeInTheDocument()
    expect(screen.queryByRole('searchbox', { name: 'Пошук відділення' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /№2|Поштомат/ })).not.toBeInTheDocument()

    const change = screen.getByRole('button', { name: 'Змінити відділення' })
    expect(change).toHaveFocus() // з клавіатури не губимося, коли список зник
    await userEvent.click(change)
    expect(screen.getByRole('searchbox', { name: 'Пошук відділення' })).toHaveFocus()
    expect(await screen.findByRole('button', { name: /Відділення №1/ })).toHaveAttribute('aria-pressed', 'true')
  })

  it('Нова Пошта не відповідає — адресу можна вписати вручну й не втратити замовлення', async () => {
    const api = installFakeApi((u) => (u.pathname.startsWith('/api/np/') ? { status: 502, body: null } : undefined))
    saveCart([item])
    const { unmount } = renderApp('/checkout')
    await fillContacts()
    await userEvent.click(screen.getByRole('radio', { name: /Нова Пошта/ }))
    await userEvent.type(screen.getByRole('combobox', { name: 'Місто' }), 'Львів')
    await userEvent.click(await screen.findByRole('button', { name: 'Вписати адресу вручну' }))
    expect(screen.getByLabelText('Місто й область')).toHaveValue('Львів')

    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
    expect(await screen.findByText(/Оберіть місто й відділення/)).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Місто й область'), ', Львівська')
    await userEvent.type(screen.getByLabelText('Відділення або поштомат'), '№5, вул. Зелена')
    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
    await waitFor(() => expect(api.orderPosts()).toHaveLength(1))
    expect(api.orderPosts()[0].body).toMatchObject({
      delivery: { method: 'nova_poshta', city_ref: null, city_name: 'Львів, Львівська', warehouse_ref: null, warehouse_name: '№5, вул. Зелена' },
    })

    // наступного разу вписане вручну не губиться, а до списку можна повернутися
    unmount()
    saveCart([item])
    renderApp('/checkout')
    expect(await screen.findByLabelText('Місто й область')).toHaveValue('Львів, Львівська')
    await userEvent.click(screen.getByRole('button', { name: 'Обрати зі списку' }))
    expect(screen.getByRole('combobox', { name: 'Місто' })).toBeInTheDocument()
  })

  it('забагато замовлень поспіль — показуємо пояснення магазину', async () => {
    installFakeApi((u, req) =>
      u.pathname === '/api/orders' && req.method === 'POST' ? { status: 429, body: { detail: 'Забагато замовлень поспіль.' } } : undefined,
    )
    saveCart([item])
    renderApp('/checkout')
    await fillContacts()
    await userEvent.click(screen.getByRole('radio', { name: /Самовивіз/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
    expect(await screen.findByText(/Забагато замовлень поспіль/)).toBeInTheDocument()
  })

  it('самовивіз не питає адресу', async () => {
    const api = installFakeApi()
    saveCart([item])
    renderApp('/checkout')
    await fillContacts()
    await userEvent.click(screen.getByRole('radio', { name: /Самовивіз/ }))
    expect(screen.queryByRole('combobox', { name: 'Місто' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
    await waitFor(() => expect(api.orderPosts()).toHaveLength(1))
    expect(api.orderPosts()[0].body).toMatchObject({ delivery: { method: 'pickup' } })
  })

  it('неправильний телефон — підказка й без відправки', async () => {
    const api = installFakeApi()
    saveCart([item])
    renderApp('/checkout')
    await fillContacts('12345')
    await userEvent.click(screen.getByRole('radio', { name: /Самовивіз/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
    expect(await screen.findByText(/Вкажіть український номер/)).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Телефон' })).toHaveAttribute('aria-invalid', 'true')
    expect(api.orderPosts()).toHaveLength(0)
  })

  it('Нова Пошта без відділення — підказка', async () => {
    const api = installFakeApi()
    saveCart([item])
    renderApp('/checkout')
    await fillContacts()
    await userEvent.click(screen.getByRole('radio', { name: /Нова Пошта/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
    expect(await screen.findByText('Оберіть місто й відділення Нової Пошти')).toBeInTheDocument()
    expect(api.orderPosts()).toHaveLength(0)
  })

  it('товару не вистачає — пояснюємо, скільки лишилось', async () => {
    installFakeApi((url, req) =>
      url.pathname === '/api/orders' && req.method === 'POST'
        ? { status: 409, body: { detail: { message: 'x', items: [{ variant_id: 11, requested: 2, available: 1 }] } } }
        : undefined,
    )
    saveCart([item])
    renderApp('/checkout')
    await fillContacts()
    await userEvent.click(screen.getByRole('radio', { name: /Самовивіз/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Підтвердити замовлення' }))
    expect(await screen.findByText(/Рюкзак шкільний Kite \(Синій \/ 15 л\): залишилось 1 шт/)).toBeInTheDocument()
    expect(location()).toBe('/checkout')
  })
})

describe('сторінка замовлення', () => {
  it('показує номер, товари, доставку', async () => {
    installFakeApi()
    renderApp('/order/secret-token-123456789')
    expect(await screen.findByRole('heading', { name: 'Замовлення №10001 прийнято' })).toBeInTheDocument()
    expect(screen.getByText(/Рюкзак шкільний Kite/)).toBeInTheDocument()
    expect(screen.getByText(/Відділення №1/)).toBeInTheDocument()
    expect(screen.getAllByText('4 798 ₴')).toHaveLength(2) // рядок товару (2 × 2 399) і підсумок
  })

  it('невідомий токен', async () => {
    installFakeApi()
    renderApp('/order/wrong')
    expect(await screen.findByText('Замовлення не знайдено')).toBeInTheDocument()
  })
})
