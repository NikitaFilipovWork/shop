import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useScrollMemory } from './scroll'

function Shell() {
  useScrollMemory()
  const navigate = useNavigate()
  return (
    <>
      <button onClick={() => navigate('/product/x')}>go</button>
      <button onClick={() => navigate('/catalog?page=2')}>page 2</button>
      <button onClick={() => navigate('/catalog?brand=Kite')}>filter</button>
      <button onClick={() => navigate(-1)}>back</button>
      <Routes>
        <Route path="*" element={null} />
      </Routes>
    </>
  )
}

const setScrollY = (y: number) => {
  Object.defineProperty(window, 'scrollY', { value: y, configurable: true })
  fireEvent.scroll(window)
}

afterEach(() => vi.unstubAllGlobals())

describe('пам’ять прокрутки', () => {
  it('нова сторінка — згори, «назад» — туди, де був покупець', async () => {
    const scroll = vi.fn()
    vi.stubGlobal('scrollTo', scroll)
    render(
      <MemoryRouter initialEntries={['/catalog']}>
        <Shell />
      </MemoryRouter>,
    )
    setScrollY(1500)

    act(() => screen.getByText('go').click())
    expect(scroll).toHaveBeenLastCalledWith(0, 0)
    setScrollY(0)

    act(() => screen.getByText('back').click())
    await waitFor(() => expect(scroll).toHaveBeenLastCalledWith(0, 1500), { timeout: 3000 })
  })

  it('друга сторінка каталогу — згори, «назад» — де був; фільтр не смикає сторінку', async () => {
    // Як справжній браузер: прокрутка одразу змінює позицію й викликає подію.
    const scroll = vi.fn((_x: number, y: number) => setScrollY(y))
    vi.stubGlobal('scrollTo', scroll)
    render(
      <MemoryRouter initialEntries={['/catalog']}>
        <Shell />
      </MemoryRouter>,
    )
    setScrollY(1800)
    act(() => screen.getByText('page 2').click())
    expect(scroll).toHaveBeenLastCalledWith(0, 0)
    act(() => screen.getByText('back').click())
    await waitFor(() => expect(scroll).toHaveBeenLastCalledWith(0, 1800), { timeout: 3000 })
    scroll.mockClear()
    act(() => screen.getByText('filter').click())
    expect(scroll).not.toHaveBeenCalled()
  })
})
