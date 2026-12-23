import { useId, useState } from 'react'
import { useApi, type NpCity, type NpWarehouse } from '../api'
import { cityLabel } from '../lib/address'
import { useDebounced } from '../lib/useDebounced'

export type NpChoice = { city: NpCity | null; warehouse: NpWarehouse | null }

/** Вибір міста (пошук з підказками) і відділення/поштомату Нової Пошти. */
export function NovaPoshtaPicker({ value, onChange }: { value: NpChoice; onChange: (v: NpChoice) => void }) {
  // Довідник Нової Пошти не відповідає — покупець вписує адресу сам, замовлення не губиться.
  const [manual, setManual] = useState(value.city !== null && !value.city.ref)
  if (manual)
    return (
      <ManualAddress
        value={value}
        onChange={onChange}
        onBack={() => {
          onChange({ city: null, warehouse: null })
          setManual(false)
        }}
      />
    )
  return (
    <div className="np">
      <CityPicker
        city={value.city}
        onPick={(city) => onChange({ city, warehouse: null })}
        onManual={(name) => {
          onChange({ city: byHandCity(name), warehouse: null })
          setManual(true)
        }}
      />
      {value.city && (
        <WarehousePicker
          key={value.city.ref}
          city={value.city}
          warehouse={value.warehouse}
          onPick={(warehouse) => onChange({ ...value, warehouse })}
          onManual={() => {
            onChange({ city: byHandCity(cityLabel(value.city!)), warehouse: null })
            setManual(true)
          }}
        />
      )}
    </div>
  )
}

const byHandCity = (name: string): NpCity => ({ ref: '', name, area: '' })

function ManualAddress({ value, onChange, onBack }: { value: NpChoice; onChange: (v: NpChoice) => void; onBack: () => void }) {
  const id = useId()
  return (
    <div className="np">
      <div className="field">
        <label htmlFor={`${id}-city`}>Місто й область</label>
        <input
          id={`${id}-city`}
          maxLength={200}
          value={value.city?.name ?? ''}
          onChange={(e) => onChange({ ...value, city: byHandCity(e.target.value) })}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-wh`}>Відділення або поштомат</label>
        <input
          id={`${id}-wh`}
          maxLength={300}
          placeholder="Номер і вулиця"
          value={value.warehouse?.name ?? ''}
          onChange={(e) => onChange({ ...value, warehouse: { ref: '', name: e.target.value, number: '', kind: 'other' } })}
        />
      </div>
      <button type="button" className="link-button" onClick={onBack}>
        Обрати зі списку
      </button>
    </div>
  )
}

function Unavailable({ onManual }: { onManual: () => void }) {
  return (
    <>
      <span className="error">Нова Пошта зараз не відповідає. </span>
      <button type="button" className="link-button" onClick={onManual}>
        Вписати адресу вручну
      </button>
    </>
  )
}

function CityPicker({
  city,
  onPick,
  onManual,
}: {
  city: NpCity | null
  onPick: (c: NpCity) => void
  onManual: (name: string) => void
}) {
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
        aria-expanded={searching && !!cities?.length}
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
      {searching && !cities?.length && (
        <div className="combo__list combo__list--note" role="status">
          {loading && <span className="muted">Шукаємо…</span>}
          {error && <Unavailable onManual={() => onManual(text.trim())} />}
          {!loading && !error && <span className="muted">Нічого не знайдено</span>}
        </div>
      )}
      {searching && !!cities?.length && (
        <ul id={`${id}-list`} role="listbox" aria-label="Міста" className="combo__list">
          {cities.map((c) => (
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
  onManual,
}: {
  city: NpCity
  warehouse: NpWarehouse | null
  onPick: (w: NpWarehouse) => void
  onManual: () => void
}) {
  const [text, setText] = useState('')
  // Обрали — список згортається, лишається саме це відділення й кнопка «Змінити».
  const [choosing, setChoosing] = useState(warehouse === null)
  // Фокус переносимо лише після дій покупця, а не коли сторінка щойно відкрилась.
  const [touched, setTouched] = useState(false)
  const query = useDebounced(text.trim(), 300)
  const { data, loading, error } = useApi<NpWarehouse[]>(
    choosing ? `/api/np/warehouses?${new URLSearchParams({ city_ref: city.ref, q: query })}` : null,
  )

  if (warehouse && !choosing)
    return (
      <fieldset className="field np__warehouses">
        <legend>Відділення або поштомат</legend>
        <div className="np__chosen">
          <span>{warehouse.name}</span>
          <button
            type="button"
            className="link-button"
            aria-label="Змінити відділення"
            autoFocus={touched}
            onClick={() => {
              setText('')
              setTouched(true)
              setChoosing(true)
            }}
          >
            Змінити
          </button>
        </div>
      </fieldset>
    )

  return (
    <fieldset className="field np__warehouses">
      <legend>Відділення або поштомат</legend>
      <input
        type="search"
        aria-label="Пошук відділення"
        placeholder="Номер або вулиця"
        autoFocus={touched}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="np__list">
        {loading && !data && <p className="muted">Завантаження…</p>}
        {error && (
          <p>
            <Unavailable onManual={onManual} />
          </p>
        )}
        {data?.length === 0 && <p className="muted">Нічого не знайдено</p>}
        {data?.map((w) => (
          <button
            key={w.ref}
            type="button"
            className="np__item"
            aria-pressed={w.ref === warehouse?.ref}
            onClick={() => {
              onPick(w)
              setTouched(true)
              setChoosing(false)
            }}
          >
            {w.name}
          </button>
        ))}
      </div>
    </fieldset>
  )
}
