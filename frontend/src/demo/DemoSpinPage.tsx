import { useApi, type ProductPage } from '../api'
import { Gallery } from '../components/Gallery'
import { LoadError } from '../components/LoadError'
import { ProductGrid } from '../components/ProductCard'
import { useTitle } from '../lib/useTitle'
import model from './bottle.glb?url'
import { demoModel } from './models'

const frames = Object.entries(import.meta.glob<string>('./frames/*.webp', { eager: true, query: '?url', import: 'default' }))
  .sort(([a], [b]) => a.localeCompare(b))
  .map(([, url]) => url)

/** Лише тестовий сайт: усі товари з моделями в одному місці й пробна пляшка з кадрами 360°. */
export default function DemoSpinPage() {
  useTitle('Товари у 3D')
  const { data, error, reload } = useApi<ProductPage>('/api/products?page_size=60')
  return (
    <div className="stack">
      <h1>Товари у 3D</h1>
      <p>Моделі побудовані за фотографіями. Чого на фото не видно, те домальовано. Відкрийте товар і крутіть його мишею, пальцем або стрілками.</p>
      {error ? <LoadError onRetry={reload} /> : data ? <ProductGrid items={data.items.filter((p) => demoModel(p.slug))} /> : <p className="muted">Завантаження…</p>}
      <div className="product">
        <Gallery images={[]} spin={frames} model={model} alt="Пробна пляшка" activeVariant={0} category="pliashky" />
        <div className="product__info panel">
          <h2>Пробна пляшка</h2>
          <p>Намальована на комп’ютері для перевірки, це не товар магазину.</p>
          <p>«Покрутити 360°» — 36 кадрів по колу, так виглядатиме товар, знятий телефоном на поворотному столику.</p>
          <p>«3D-модель» — файл GLB: його можна крутити ще й угору-вниз.</p>
        </div>
      </div>
    </div>
  )
}
