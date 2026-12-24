/** Turns recorded telemetry into plots. This table is the only place that knows signal names;
 *  a signal it has never seen is still offered, under its recorded name. */
import type { RunRecord } from './record'

export type Signal = {
  key: string
  label: string
  unit: string
  parts: string[]
  /** One array per part. */
  values: number[][]
  /** Drawn as a wide band behind: the plan, or the command. */
  under?: number[][]
  underLabel?: string
  /** Each value holds until the next row, and the last row is only an end marker. */
  held?: boolean
  /** Worked out here from recorded values, not recorded. Always shown as such. */
  derived?: string
  limits?: { label: string; value: number }[]
  shown: boolean
}

type Known = { label: string; unit: string; under?: string; underLabel?: string; held?: boolean; shown?: boolean }
const KNOWN: Record<string, Known> = {
  position_m: { label: 'Position', unit: 'm', under: 'reference_position_m', underLabel: 'plan', shown: true },
  velocity_m_s: { label: 'Velocity', unit: 'm/s', under: 'reference_velocity_m_s', underLabel: 'plan', shown: true },
  applied_force_n: { label: 'Force', unit: 'N', under: 'commanded_force_n', underLabel: 'command', held: true, shown: true },
  mass_kg: { label: 'Mass', unit: 'kg' },
  saturated: { label: 'Thrust Saturated', unit: 'yes = 1', held: true },
}
const UNDER = new Set(Object.values(KNOWN).map((k) => k.under))

const columns = (rows: RunRecord['telemetry'][string]): number[][] => {
  const first = rows[0]
  if (!Array.isArray(first)) return [(rows as (number | boolean)[]).map(Number)]
  return first.map((_, i) => (rows as number[][]).map((r) => r[i]!))
}
const size = (cols: number[][]) => cols[0]!.map((_, i) => Math.hypot(...cols.map((c) => c[i]!)))
const partNames = (n: number, frame: string) =>
  n === 1 ? ['Value'] : n === 3 ? (frame.endsWith('_enu') ? ['East', 'North', 'Up'] : ['x', 'y', 'z']) : Array.from({ length: n }, (_, i) => String(i + 1))

export function signals(r: RunRecord): Signal[] {
  if (!r.time.length) return []
  const out: Signal[] = []
  for (const [key, rows] of Object.entries(r.telemetry)) {
    if (UNDER.has(key)) continue
    const known = KNOWN[key]
    const values = columns(rows)
    const under = known?.under && r.telemetry[known.under]
    out.push({
      key, values, parts: partNames(values.length, r.frame), label: known?.label ?? key, unit: known?.unit ?? '',
      under: under ? columns(under) : undefined, underLabel: known?.underLabel, held: known?.held, shown: known ? !!known.shown : true,
    })
  }
  const find = (key: string) => out.find((s) => s.key === key)
  const force = find('applied_force_n')
  if (force)
    out.push({
      key: 'thrust', label: 'Thrust', unit: 'N', parts: ['Size'], values: [size(force.values)], under: force.under && [size(force.under)],
      underLabel: 'command', held: true, shown: true, derived: 'Size of the recorded force',
      limits: r.thrustLimits && [{ label: 'Min', value: r.thrustLimits[0] }, { label: 'Max', value: r.thrustLimits[1] }],
    })
  const most = r.thrustLimits?.[1]
  if (force && most)
    out.push({ key: 'throttle', label: 'Throttle', unit: '%', parts: ['Size'], values: [size(force.values).map((f) => (100 * f) / most)], held: true, shown: false, derived: "Recorded force as a share of the engine's maximum" })
  if (force?.values.length === 3)
    out.push({ key: 'tilt', label: 'Tilt', unit: '°', parts: ['Size'], values: [pointing(r).map((p) => (Math.acos(Math.min(1, Math.max(-1, p[2]!))) * 180) / Math.PI)], held: true, shown: false, derived: 'Angle between the recorded force and vertical. The run records no attitude' })
  const mass = find('mass_kg')
  if (mass) {
    const m = mass.values[0]!
    out.push({ key: 'propellant', label: 'Propellant Used', unit: 'kg', parts: ['Used'], values: [m.map((v) => m[0]! - v)], shown: true, derived: 'Starting mass minus recorded mass' })
  }
  const velocity = find('velocity_m_s')
  if (velocity)
    out.push({ key: 'speed', label: 'Speed', unit: 'm/s', parts: ['Size'], values: [size(velocity.values)], under: velocity.under && [size(velocity.under)], underLabel: 'plan', shown: false, derived: 'Size of the recorded velocity' })
  return out
}

/** The direction of the recorded force at each row. While there is none, the last direction stays. */
export function pointing(r: RunRecord): [number, number, number][] {
  let last: [number, number, number] = [0, 0, 1]
  return ((r.telemetry.applied_force_n as number[][] | undefined) ?? r.time.map(() => [0, 0, 0])).map((f) => {
    const n = Math.hypot(...f)
    return (last = n > 0 ? [f[0]! / n, f[1]! / n, f[2]! / n] : last)
  })
}

/** The value at a row, or none where a held signal has ended. */
export const valueAt = (s: Signal, part: number, k: number): number | undefined =>
  s.held && k === s.values[part]!.length - 1 ? undefined : s.values[part]![k]

export const partColor = (s: Signal, part: number) => (s.parts.length === 1 ? 'scalar' : `axis-${(part % 3) + 1}`)
