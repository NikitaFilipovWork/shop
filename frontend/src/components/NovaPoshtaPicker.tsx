import { useId, useState } from 'react'
import { useApi, type NpCity, type NpWarehouse } from '../api'
import { useDebounced } from '../lib/useDebounced'

export type NpChoice = { city: NpCity | null; warehouse: NpWarehouse | null }

/** Вибір міста (пошук з підказками) і відділення/поштомату Нової Пошти. */
export function NovaPoshtaPicker({ value, onChange }: { value: NpChoice; onChange: (v: NpChoice) => void }) {
  return (
    <div className="np">
      <CityPicker city={value.city} onPick={(city) => onChange({ city, warehouse: null })} />
      {value.city && (
        <WarehousePicker
          key={value.city.ref}
          city={value.city}
          warehouse={value.warehouse}
          onPick={(warehouse) => onChange({ ...value, warehouse })}
        />
      )}
    </div>
  )
}

function CityPicker({ city, onPick }: { city: NpCity | null; onPick: (c: NpCity) => void }) {
  const id = useId()
  const [text, setText] = useState(city?.name ?? '')
  const [open, setOpen] = useState(false)
  const query = useDebounced(text.trim(), 300)
  const searching = open && query.length >= 2
  const { data: cities, loading, error } = useApi<NpCity[]>(
    searching ? `/api/np/cities?${new URLSearchParams({ q: query })}` : null,
  )

  return (
    <div className="field combo">
      <label htmlFor={`${id}-input`}>Місто</label>
      <input
        id={`${id}-input`}
        role="combobox"
        aria-expanded={searching}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        autoComplete="off"
        placeholder="Почніть вводити назву"
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setOpen(true)
        }}
      />
      {searching && (
        <ul id={`${id}-list`} role="listbox" className="combo__list">
          {loading && <li className="muted">Шукаємо…</li>}
          {error && <li className="error">Нова Пошта не відповідає, спробуйте ще раз</li>}
          {!loading && cities?.length === 0 && <li className="muted">Нічого не знайдено</li>}
          {cities?.map((c) => (
            <li
              key={c.ref}
              role="option"
              aria-selected={c.ref === city?.ref}
              tabIndex={0}
              onClick={() => {
                onPick(c)
                setText(c.name)
                setOpen(false)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  onPick(c)
                  setText(c.name)
                  setOpen(false)
                }
              }}
            >
              {c.name}, {c.area}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function WarehousePicker({
  city,
  warehouse,
  onPick,
}: {
  city: NpCity
  warehouse: NpWarehouse | null
  onPick: (w: NpWarehouse) => void
}) {
  const [text, setText] = useState('')
  const query = useDebounced(text.trim(), 300)
  const { data, loading, error } = useApi<NpWarehouse[]>(
    `/api/np/warehouses?${new URLSearchParams({ city_ref: city.ref, q: query })}`,
  )

  return (
    <fieldset className="field np__warehouses">
      <legend>Відділення або поштомат</legend>
      <input
        type="search"
        aria-label="Пошук відділення"
        placeholder="Номер або вулиця"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="np__list">
        {loading && !data && <p className="muted">Завантаження…</p>}
        {error && <p className="error">Нова Пошта не відповідає, спробуйте ще раз</p>}
        {data?.length === 0 && <p className="muted">Нічого не знайдено</p>}
        {data?.map((w) => (
          <label key={w.ref} className="check np__item">
            <input type="radio" name="np-warehouse" checked={w.ref === warehouse?.ref} onChange={() => onPick(w)} />
            {w.name}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
