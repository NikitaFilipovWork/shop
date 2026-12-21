/** Наявність: зелений — є, бурштиновий — мало, сірий — немає. */
export function stockText(stock: number): { text: string; tone: 'ok' | 'low' | 'none' } {
  if (stock <= 0) return { text: 'Немає в наявності', tone: 'none' }
  if (stock <= 3) return { text: `Залишилось ${stock} шт`, tone: 'low' }
  return { text: 'В наявності', tone: 'ok' }
}

export function StockLabel({ stock }: { stock: number }) {
  const s = stockText(stock)
  return <span className={`stock stock--${s.tone}`}>{s.text}</span>
}
