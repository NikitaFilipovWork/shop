import { useLocation } from 'react-router-dom'

/** Показывает текущий адрес — чтобы тест мог проверить, куда перешла страница. */
export function LocationProbe() {
  const loc = useLocation()
  return <output data-testid="location" hidden>{loc.pathname + loc.search}</output>
}
