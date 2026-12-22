/** Прості лінійні іконки з макета. Усі декоративні (aria-hidden). */
type P = { size?: number }
const base = (size: number) => ({
  'aria-hidden': true,
  width: size,
  height: size,
  fill: 'none',
  stroke: 'currentColor',
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
})

export const SearchIcon = ({ size = 22 }: P) => (
  <svg {...base(size)} viewBox="0 0 24 24" strokeWidth={2.2}>
    <circle cx="11" cy="11" r="7" />
    <path d="M20 20l-4-4" />
  </svg>
)

export const CartIcon = ({ size = 22 }: P) => (
  <svg {...base(size)} viewBox="0 0 24 24" strokeWidth={2}>
    <path d="M3 4h2l2.4 11h11L21 8H6.2" />
    <circle cx="9" cy="19.5" r="1.5" />
    <circle cx="17" cy="19.5" r="1.5" />
  </svg>
)

export const MenuIcon = ({ size = 22 }: P) => (
  <svg {...base(size)} viewBox="0 0 24 24" strokeWidth={2.2}>
    <path d="M4 6h16M4 12h16M4 18h16" />
  </svg>
)

export const HeartIcon = ({ size = 22, filled = false }: P & { filled?: boolean }) => (
  <svg {...base(size)} viewBox="0 0 24 24" strokeWidth={2} fill={filled ? 'currentColor' : 'none'}>
    <path d="M12 20s-7.5-4.6-9.2-9.1C1.5 7.300 3.700 4.500 6.800 4.500c2.200 0 4 1.200 5.200 3 1.200-1.800 3-3 5.200-3 3.100 0 5.300 2.800 4 6.400C19.500 15.400 12 20 12 20z" />
  </svg>
)

export const CheckIcon = ({ size = 22 }: P) => (
  <svg {...base(size)} viewBox="0 0 24 24" strokeWidth={2.4}>
    <path d="M5 12.5l4.5 4.5L19 7.5" />
  </svg>
)

export const ChevronIcon = ({ size = 22, dir = 'right' }: P & { dir?: 'left' | 'right' }) => (
  <svg {...base(size)} viewBox="0 0 24 24" strokeWidth={2.2}>
    <path d={dir === 'right' ? 'M9 5l7 7-7 7' : 'M15 5l-7 7 7 7'} />
  </svg>
)

const kinds: Record<string, string[]> = {
  riukzaky: ['M24 14v-3a8 8 0 0 1 16 0v3', 'rect:14,14,36,42,10', 'rect:21,36,22,12,4'],
  sumky: ['M14 22h36l-4 34H18z', 'M24 22v-4a8 8 0 0 1 16 0v4'],
  penaly: ['rect:6,20,52,24,12', 'M16 32h32'],
  pliashky: ['M27 6h10v7l4 6v35a4 4 0 0 1-4 4H27a4 4 0 0 1-4-4V19l4-6z', 'M23 32h18'],
  termosy: ['M25 6h14v8H25z', 'rect:21,14,22,44,6', 'M21 26h22'],
  kantseliariia: ['rect:14,8,36,48,4', 'M22 20h20', 'M22 30h20', 'M22 40h12'],
}

/** Заглушка замість фото: силует товару за категорією. */
export const ProductGlyph = ({ category, size = 84 }: { category: string | null; size?: number }) => (
  <svg {...base(size)} viewBox="0 0 64 64" strokeWidth={2.5}>
    {(kinds[category ?? ''] ?? kinds.kantseliariia).map((d) => {
      if (d.startsWith('rect:')) {
        const [x, y, w, h, r] = d.slice(5).split(',').map(Number)
        return <rect key={d} x={x} y={y} width={w} height={h} rx={r} />
      }
      return <path key={d} d={d} />
    })}
  </svg>
)
