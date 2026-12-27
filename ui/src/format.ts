/** Plot readouts: fixed places, so digits do not jump during playback. */
export function reading(v: number): string {
  const a = Math.abs(v)
  const s = v.toFixed(a >= 1000 ? 0 : a >= 100 ? 1 : 2)
  return Number(s) === 0 ? s.replace('-', '') : s
}

/** Check values span fourteen orders of magnitude. */
export function precise(v: number): string {
  const a = Math.abs(v)
  return a !== 0 && (a < 1e-3 || a >= 1e5) ? v.toExponential(2) : String(Number(v.toPrecision(4)))
}

/** A recorded setting of any kind, with its unit. */
export function quantity(v: unknown, unit = ''): string {
  if (Array.isArray(v)) return Array.isArray(v[0]) ? `${v.length} ${v[0].length === 2 ? 'Points' : 'Places'}` : `${v.map((x) => quantity(x)).join(', ')} ${unit}`
  if (typeof v !== 'number') return titled(String(v))
  const plain = Number.isInteger(v) && Math.abs(v) < 1e7 ? String(v) : precise(v)
  return `${plain}${unit === '°' || !unit ? unit : ` ${unit}`}`
}

/** Labels read in Title Case, whatever the record calls them: target_reached is Target Reached. Units such as m/s stay as they are. */
export const titled = (s: string) => s.replaceAll('_', ' ').replace(/(^|\s)[a-z](?!\/)/g, (c) => c.toUpperCase())

export function ticks(end: number, count: number): number[] {
  const raw = end / count
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw)!
  return Array.from({ length: Math.floor(end / step + 1e-9) + 1 }, (_, i) => Number((i * step).toPrecision(12)))
}
