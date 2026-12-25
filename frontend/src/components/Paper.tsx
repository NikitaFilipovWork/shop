import { useState, type CSSProperties, type ImgHTMLAttributes } from 'react'
import { paperOf } from '../lib/paper'

/** Фото товару на аркуші кольорового паперу. Поки фото вантажиться або воно безбарвне — колір категорії. */
export function Paper({
  category,
  className = '',
  ...img
}: { category: string | null; className?: string } & Omit<ImgHTMLAttributes<HTMLImageElement>, 'className'>) {
  const [color, setColor] = useState<string | null>(null)
  return (
    <span
      className={`paper tint-${category ?? 'other'} ${className}`}
      style={color ? ({ '--paper': color } as CSSProperties) : undefined}
    >
      <img alt="" draggable={false} {...img} onLoad={(e) => setColor(paperOf(e.currentTarget))} />
    </span>
  )
}
