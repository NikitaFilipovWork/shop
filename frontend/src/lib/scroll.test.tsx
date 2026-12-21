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
})
