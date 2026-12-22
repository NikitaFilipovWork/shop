import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AppRoutes } from '../App'
import { CartProvider } from '../cart/CartContext'
import { FavoritesProvider } from '../favorites/FavoritesContext'
import { LocationProbe } from './LocationProbe'

/** Отрисовать приложение целиком, открыв указанный адрес. */
export function renderApp(route = '/') {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <CartProvider><FavoritesProvider>
        <AppRoutes />
        <LocationProbe />
      </FavoritesProvider></CartProvider>
    </MemoryRouter>,
  )
}
