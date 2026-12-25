/** «Збільшити» й «Зменшити»; null — далі нікуди. */
export function ZoomButtons({ onIn, onOut }: { onIn: (() => void) | null; onOut: (() => void) | null }) {
  return (
    <div className="turn__zoom">
      <button type="button" aria-label="Збільшити" disabled={!onIn} onClick={() => onIn?.()}>
        +
      </button>
      <button type="button" aria-label="Зменшити" disabled={!onOut} onClick={() => onOut?.()}>
        −
      </button>
    </div>
  )
}
