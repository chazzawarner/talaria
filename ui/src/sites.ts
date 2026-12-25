/** Where a landing is meant to end, and each change of it in flight. */
import type { RunRecord } from './record'

type P = [number, number, number]
/** From distances along a curved surface, and height, to its site's own flat axes. */
export function place(east: number, north: number, height: number, radius: number): P {
  const [lon, lat, r] = [east / radius, north / radius, radius + height]
  // The last is r cos(lat) cos(lon) - radius, without losing the small difference of two large numbers.
  return [r * Math.cos(lat) * Math.sin(lon), r * Math.sin(lat), height - r * (2 * Math.sin(lat / 2) ** 2 + 2 * Math.cos(lat) * Math.sin(lon / 2) ** 2)]
}

export type Site = { /** The first row it holds for. */ k: number; at: P; /** Metres from the one before. */ moved: number }
/** Nearer than this is the same place: a plan's own rounding, not a decision. */
const SAME_M = 0.1

function changes(found: { k: number; at: P }[]): Site[] {
  const out: Site[] = []
  for (const { k, at } of found) {
    const last = out.at(-1)
    const moved = last ? Math.hypot(at[0] - last.at[0], at[1] - last.at[1]) : 0
    if (!last || moved > SAME_M) out.push({ k, at, moved })
  }
  return out
}

/** The landing site as guidance had it, from the start. More than one if it changed its mind. */
export function landingSites(r: RunRecord): Site[] {
  if (r.problem === 'lunar_landing') {
    const last = r.scenario.flight.phases.length - 1
    // Before the last phase guidance aims at places on the way, and lands where that phase will aim.
    const [x, y] = r.scenario.flight.phases[last].target_m
    const ground = ([e, n]: number[]): P => place(e!, n!, 0, r.scenario.place.radius_m)
    const phase = r.telemetry.phase as number[] | undefined
    const aimed = (r.telemetry.target_m ?? []) as number[][]
    return changes([{ k: 0, at: ground([x, y]) }, ...aimed.flatMap((t, k) => (phase && phase[k]! >= last ? [{ k, at: ground(t) }] : []))])
  }
  const started = r.telemetry.plan_start_s as number[] | undefined
  if (!r.plans || !started) return []
  const origin = r.scenario.target?.position_m ?? [0, 0, 0]
  return changes(r.plans.flatMap((p) => {
    const k = started.findIndex((s) => Math.abs(s - p.start) < 1e-9)
    const end = p.path.at(-1)!
    return k < 0 ? [] : [{ k, at: [end[0]! - origin[0], end[1]! - origin[1], 0] as P }]
  }))
}

/** What a flight in phases is heading for at a row: a place in space, until it only has to come down. */
export function aimPoint(r: RunRecord, k: number): P | undefined {
  const phase = r.scenario.flight?.phases?.[(r.telemetry.phase as number[] | undefined)?.[k] ?? -1]
  const at = (r.telemetry.target_m as number[][] | undefined)?.[k]
  if (!phase || !at) return
  // The first row is from before guidance has given an order.
  const set = [phase.target_m, ...phase.retargets.map((t: { target_m: number[] }) => t.target_m)].some((t) => Math.hypot(t[0] - at[0]!, t[1] - at[1]!) < 1e-6)
  return set ? place(at[0]!, at[1]!, phase.target_m[2], r.scenario.place.radius_m) : undefined
}
