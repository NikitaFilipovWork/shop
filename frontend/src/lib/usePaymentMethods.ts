import { useApi } from '../api'

export type PaymentMethods = { online: boolean; cod: boolean }

/** Які способи оплати зараз доступні. null — ще завантажуємо. Сервер не відповів — показуємо обидва. */
export function usePaymentMethods(): PaymentMethods | null {
  const { data, error } = useApi<PaymentMethods>('/api/payments/methods')
  return data ?? (error ? { online: true, cod: true } : null)
}
