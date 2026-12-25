import { lazy, Suspense } from 'react'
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
import { ModelPreviewPage } from './pages/ModelPreviewPage'
import { NotFoundPage } from './pages/SimplePages'

// Умова всередині — щоб пробний товар не потрапляв у збірку справжнього сайту.
const DemoSpinPage = lazy(() => (import.meta.env.VITE_DEMO === '1' ? import('./demo/DemoSpinPage') : Promise.reject(new Error('demo'))))
const RoomPage = lazy(() => (import.meta.env.VITE_DEMO === '1' ? import('./demo/room/RoomPage') : Promise.reject(new Error('demo'))))

export function AppRoutes() {
  return (
    <Routes>
      <Route path="3d-preview" element={<ModelPreviewPage />} />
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
        {import.meta.env.VITE_DEMO === '1' && (
          <Route
            path="kimnata"
            element={
              <Suspense fallback={<p className="muted">Завантаження…</p>}>
                <RoomPage />
              </Suspense>
            }
          />
        )}
        {import.meta.env.VITE_DEMO === '1' && (
          <Route
            path="demo-3d"
            element={
              <Suspense fallback={<p className="muted">Завантаження…</p>}>
                <DemoSpinPage />
              </Suspense>
            }
          />
        )}
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
