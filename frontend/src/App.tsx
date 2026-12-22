import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { CartPage } from './pages/CartPage'
import { CatalogPage } from './pages/CatalogPage'
import { FavoritesPage } from './pages/FavoritesPage'
import { HomePage } from './pages/HomePage'
import { ProductPage } from './pages/ProductPage'
import { CheckoutPage } from './pages/CheckoutPage'
import { OrderPage } from './pages/OrderPage'
import { ContactsPage, DeliveryPage, OfferPage, PrivacyPage, ReturnsPage } from './pages/InfoPages'
import { MyOrdersPage } from './pages/MyOrdersPage'
import { NotFoundPage } from './pages/SimplePages'

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="catalog" element={<CatalogPage />} />
        <Route path="catalog/:category" element={<CatalogPage />} />
        <Route path="product/:slug" element={<ProductPage />} />
        <Route path="cart" element={<CartPage />} />
        <Route path="checkout" element={<CheckoutPage />} />
        <Route path="order/:token" element={<OrderPage />} />
        <Route path="favorites" element={<FavoritesPage />} />
        <Route path="orders" element={<MyOrdersPage />} />
        <Route path="delivery" element={<DeliveryPage />} />
        <Route path="returns" element={<ReturnsPage />} />
        <Route path="contacts" element={<ContactsPage />} />
        <Route path="offer" element={<OfferPage />} />
        <Route path="privacy" element={<PrivacyPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
