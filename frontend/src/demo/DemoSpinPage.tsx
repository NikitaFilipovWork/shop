import { Gallery } from '../components/Gallery'
import { useTitle } from '../lib/useTitle'
import model from './bottle.glb?url'

const frames = Object.entries(import.meta.glob<string>('./frames/*.webp', { eager: true, query: '?url', import: 'default' }))
  .sort(([a], [b]) => a.localeCompare(b))
  .map(([, url]) => url)

/** Лише тестовий сайт: показати, як крутитиметься товар, поки справжніх кадрів і моделей ще немає. */
export default function DemoSpinPage() {
  useTitle('Пробний товар у 3D')
  return (
    <div className="product">
      <Gallery images={[]} spin={frames} model={model} alt="Пробна пляшка" activeVariant={0} category="pliashky" />
      <div className="product__info panel">
        <h1>Пробна пляшка</h1>
        <p>Намальована на комп’ютері для перевірки, це не товар магазину.</p>
        <p>«Покрутити 360°» — 36 кадрів по колу, так виглядатиме товар, знятий телефоном на поворотному столику.</p>
        <p>«3D-модель» — файл GLB: його можна крутити ще й угору-вниз.</p>
        <p className="muted">Крутити можна мишею, пальцем або стрілками на клавіатурі.</p>
      </div>
    </div>
  )
}
