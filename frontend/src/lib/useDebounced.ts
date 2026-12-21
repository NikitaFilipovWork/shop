import { useEffect, useState } from 'react'

/** Значення, яке оновлюється лише після паузи у введенні (щоб не смикати API на кожну літеру). */
export function useDebounced<T>(value: T, ms = 300): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return debounced
}
