import { useState, type FormEvent } from 'react'
import { postJson } from '../api'
import { loadCustomer } from '../lib/customer'

/** Товару немає: лишити email і отримати один лист, коли він з'явиться. */
export function NotifyForm({ variantId }: { variantId: number }) {
  const [email, setEmail] = useState(() => loadCustomer().email)
  const [state, setState] = useState<'idle' | 'busy' | 'done' | 'error'>('idle')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setState('busy')
    try {
      await postJson(`/api/variants/${variantId}/notify`, { email: email.trim() })
      setState('done')
    } catch {
      setState('error')
    }
  }

  if (state === 'done')
    return (
      <p className="notice notice--ok" role="status">
        Готово. Надішлемо один лист на {email.trim()}, щойно товар з’явиться.
      </p>
    )
  return (
    <form className="notify stack stack--tight" onSubmit={submit}>
      <p className="muted">Цього варіанта зараз немає. Залиште email — напишемо, коли він буде в наявності.</p>
      <div className="notify__row">
        <input
          type="email"
          required
          aria-label="Email для сповіщення"
          placeholder="olena@example.com"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <button type="submit" className="btn btn--ghost" disabled={state === 'busy'}>
          Повідомити, коли з’явиться
        </button>
      </div>
      {state === 'error' && (
        <p className="error" role="alert">
          Не вдалося записати. Перевірте email або спробуйте за кілька хвилин.
        </p>
      )}
    </form>
  )
}
