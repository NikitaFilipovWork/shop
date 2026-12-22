/** Магазин не відповів: чесно кажемо й даємо повторити, а не показуємо порожню сторінку. */
export function LoadError({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="panel empty" role="alert">
      <p>Не вдалося завантажити товари. Перевірте інтернет і спробуйте ще раз.</p>
      <button type="button" className="btn btn--ghost" onClick={onRetry}>
        Спробувати ще раз
      </button>
    </div>
  )
}
