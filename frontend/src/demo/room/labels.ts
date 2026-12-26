/** Ярлички над речами: якщо стоять тісно, верхні піднімаються на довшій нитці й не закривають один одного. */
export type Label = { x: number; y: number; w: number; h: number }
export type Placed = { x: number; y: number; /** Довжина нитки. */ thread: number; /** На скільки папірець зсунуто від нитки. */ shift: number }

/** Чи видно точку речі: ярличок речі поза кадром не показуємо. */
export const inView = ({ x, y }: { x: number; y: number }, width: number, height: number) => x > -4 && x < width + 4 && y > 0 && y < height + 4

const GAP = 5
const THREAD = 12

/** x, y — точка на речі; відповідь — низ і середина папірця. Порядок відповідей той самий. */
export function spread(labels: Label[], width: number, top = 0): Placed[] {
  const done: { l: number; r: number; t: number; b: number }[] = []
  const out: Placed[] = []
  // Знизу вгору: ближчі до глядача лишаються біля своїх речей.
  for (const i of labels.map((_, k) => k).sort((a, b) => labels[b].y - labels[a].y || a - b)) {
    const { x, y, w, h } = labels[i]
    const cx = w + 2 * GAP < width ? Math.min(width - w / 2 - GAP, Math.max(w / 2 + GAP, x)) : x
    let b = y - THREAD
    for (let moved = true; moved; ) {
      moved = false
      for (const q of done) {
        if (cx - w / 2 < q.r + GAP && cx + w / 2 > q.l - GAP && b - h < q.b + GAP && b > q.t - GAP) {
          b = q.t - GAP
          moved = true
        }
      }
    }
    b = Math.max(b, top + h)
    done.push({ l: cx - w / 2, r: cx + w / 2, t: b - h, b })
    out[i] = { x: cx, y: b, thread: Math.max(0, y - b), shift: x - cx }
  }
  return out
}
