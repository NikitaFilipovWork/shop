import { useState } from 'react'

/** Кількість: − поле +. Поле можна стерти й вписати нове число; межі (1…залишок) застосовуємо після введення. */
export function QtyInput({ value, max, onChange }: { value: number; max: number; onChange: (qty: number) => void }) {
  const [draft, setDraft] = useState<string | null>(null)
  const clamp = (n: number) => Math.max(1, Math.min(Math.floor(n) || 1, max))
  const commit = () => {
    if (draft !== null && draft.trim() !== '') onChange(clamp(Number(draft)))
    setDraft(null)
  }
  return (
    <div className="qty">
      <button type="button" aria-label="Менше" disabled={value <= 1} onClick={() => onChange(clamp(value - 1))}>
        −
      </button>
      <input
        type="number"
        inputMode="numeric"
        aria-label="Кількість"
        min={1}
        max={max}
        value={draft ?? value}
        onChange={(e) => {
          setDraft(e.target.value)
          const n = Number(e.target.value)
          // Правильне число діє одразу: можна натиснути «Купити», не виходячи з поля.
          if (Number.isInteger(n) && n >= 1 && n <= max) onChange(n)
        }}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') commit()
        }}
      />
      <button type="button" aria-label="Більше" disabled={value >= max} onClick={() => onChange(clamp(value + 1))}>
        +
      </button>
    </div>
  )
}
