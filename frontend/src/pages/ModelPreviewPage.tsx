import { useSearchParams } from 'react-router-dom'
import { ModelViewer } from '../components/ModelViewer'
import { useTitle } from '../lib/useTitle'

/** Модель на весь екран — у рамці на сторінці товару в адмінці. Чужі адреси не відкриваємо. */
export function ModelPreviewPage() {
  const [params] = useSearchParams()
  const url = params.get('model') ?? ''
  useTitle('Перегляд 3D-моделі')
  return (
    <main className="model-preview tint-other">
      <h1 className="visually-hidden">Перегляд 3D-моделі</h1>
      {/^\/media\/products\/\d+\/[0-9a-f]{32}\.glb$/.test(url) ? (
        <ModelViewer url={url} alt="модель з адмінки" />
      ) : (
        <p className="turn__message">Модель не знайдено</p>
      )}
    </main>
  )
}
