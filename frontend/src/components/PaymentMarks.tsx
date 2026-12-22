import { usePaymentMethods } from '../lib/usePaymentMethods'

/** Значки карток у підвалі: банки перевіряють їх на сайті. Поки картку не приймаємо — не обіцяємо. */
export function PaymentMarks() {
  if (!usePaymentMethods()?.online) return null
  return (
    <ul className="pay-marks" aria-label="Способи оплати">
      <li>
        <svg role="img" aria-label="Visa" viewBox="0 0 60 24" width="52" height="22">
          <text x="30" y="18" textAnchor="middle" fontFamily="Arial, sans-serif" fontSize="17" fontStyle="italic" fontWeight="800" fill="#1A1F71">
            VISA
          </text>
        </svg>
      </li>
      <li>
        <svg role="img" aria-label="Mastercard" viewBox="0 0 40 24" width="38" height="22">
          <circle cx="15" cy="12" r="9" fill="#EB001B" />
          <circle cx="25" cy="12" r="9" fill="#F79E1B" />
          <path d="M20 4.5a9 9 0 0 1 0 15 9 9 0 0 1 0-15z" fill="#FF5F00" />
        </svg>
      </li>
      <li>
        <svg role="img" aria-label="Apple Pay" viewBox="0 0 84 24" width="72" height="22">
          <text x="42" y="17" textAnchor="middle" fontFamily="-apple-system, Arial, sans-serif" fontSize="14" fontWeight="600" fill="#000">
            Apple Pay
          </text>
        </svg>
      </li>
      <li>
        <svg role="img" aria-label="Google Pay" viewBox="0 0 90 24" width="76" height="22">
          <text x="45" y="17" textAnchor="middle" fontFamily="Arial, sans-serif" fontSize="14" fontWeight="600" fill="#3C4043">
            Google Pay
          </text>
        </svg>
      </li>
    </ul>
  )
}
