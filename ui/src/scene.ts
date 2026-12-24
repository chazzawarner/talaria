/** What a record puts in 3D: craft, ground, arrows. Each problem fills in the same few things, so the view
 *  itself knows nothing about landing. All of it is recorded, or says where it is not. */
import { Quaternion, Vector3 } from 'three'
import type { RunRecord } from './record'
import { engine, pointing, vectors } from './signals'

export type P = [number, number, number]
/** Exhaust or a burn: which way it leaves, and how long to draw it, from 0 to 1. */
export type Push = { dir: P; share: number }
export type Shape =
  /** A stand-in with its feet at the recorded position. */
  | { kind: 'lander'; radius: number; height: number }
  /** Body and legs at their recorded sizes, about the centre of mass. */
  | { kind: 'legged'; radius: number; height: number; soles: number; footprint: number; foot: number; stroke: number[][] }
  /** A long body along x with a docking port, and a ring on the one that carries it. */
  | { kind: 'port'; radius: number; half: number; port: number; ring?: { radius: number; reach: number[]; latched: boolean[] } }
  | { kind: 'point' }
export type Craft = {
  key?: 'chaser' | 'target'
  label: string
  /** What about its drawing is not recorded. */
  tag?: string
  tagNote?: string
  path: P[]
  /** Body axes to world axes, at a row. */
  turn: (k: number) => Quaternion
  /** In body axes. */
  push?: (k: number) => Push | undefined
  touching?: (k: number) => boolean
  shape: Shape
  /** The line through its body, for finding it under the pointer. */
  spine: [P, P]
  tall: number
}
export type Scene = {
  craft: Craft[]
  plan: P[]
  planDots: P[]
  start?: P
  target?: P
  centre: P
  size: number
  top: number
  /** Which way along the third axis is up on screen. */
  up: 1 | -1
  ground?: { slope: number }
  /** A grid through the target where there is no ground. */
  orbitPlane: boolean
  /** Changes of velocity, where they happened. */
  burns: { k: number; at: P; dir: P; share: number }[]
  pushLabel?: string
  pushNote?: string
  glideHalfAngleDeg?: number
}

const STILL = new Quaternion()
const UP = new Vector3(0, 0, 1)
const facing = (r: RunRecord, key: string) => {
  const rows = r.telemetry[key] as number[][] | undefined
  return (k: number) => { const q = rows?.[k]; return q?.length === 4 ? new Quaternion(q[1], q[2], q[3], q[0]) : STILL }
}
const opposite = (f: number[], most: number): Push | undefined => {
  const n = Math.hypot(...f)
  return n > 0 && most > 0 ? { dir: f.map((v) => -v / n) as P, share: n / most } : undefined
}
const EXHAUST = { pushLabel: 'Exhaust', pushNote: 'Leaves the nozzle opposite to the recorded force. Its length is the throttle' }
const touches = (r: RunRecord) => { const f = vectors(r.telemetry, 'contact_force_n'); return (k: number) => !!f?.[k]?.some((v) => v !== 0) }

/** A body of even density with the recorded mass and inertia would be this size. */
function cylinder({ mass_kg: m, inertia_kg_m2: [x, y], port_m: port }: { mass_kg: number; inertia_kg_m2: number[]; port_m: number }) {
  const radius = Math.sqrt((2 * x!) / m)
  return { radius, half: Math.min(port * 0.95, Math.sqrt(Math.max(0, (12 * y!) / m - 3 * radius ** 2)) / 2 || port * 0.95) }
}

type Parts = Pick<Scene, 'craft'> & Partial<Scene>
const PROBLEMS: Record<string, (r: RunRecord, path: P[], from: (p?: number[]) => P | undefined) => Parts | undefined> = {
  landing(r, path, from) {
    const force = vectors(r.telemetry, 'applied_force_n')
    const most = engine(r)?.max_thrust_n ?? 0
    const visual = r.vehicle?.visual
    const up = pointing(r)
    const height = visual?.body_height_m ?? 2
    return {
      craft: [{
        label: 'Lander', tag: 'Attitude Calculated', tagNote: 'The run records no attitude, so the lander is drawn pointing along its recorded thrust', path,
        turn: (k) => new Quaternion().setFromUnitVectors(UP, new Vector3(...up[k]!)), push: (k) => { const f = force?.[k]; return f && opposite([0, 0, Math.hypot(...f)], most) },
        // Ground contact ends this kind of run, so only the last row can be touching.
        touching: (k) => k === path.length - 1 && path[k]![2] < 0.05,
        shape: { kind: 'lander', radius: visual?.body_radius_m ?? 1.5, height }, spine: [[0, 0, 0], [0, 0, height]], tall: height,
      }],
      plan: (vectors(r.telemetry, 'reference_position_m') ?? []).map((p) => from(p)!), start: from(r.scenario.initial?.position_m), target: [0, 0, 0], ground: { slope: 0 },
      glideHalfAngleDeg: r.scenario.constraints?.glide_slope_half_angle_deg ?? undefined, ...EXHAUST,
    }
  },
  attitude_landing(r, path, from) {
    const thrust = vectors(r.telemetry, 'thrust_n')
    const most = engine(r)?.max_thrust_n ?? 0
    return {
      craft: [{
        label: 'Lander', tag: 'Size Illustrative', tagNote: 'The run records attitude but no dimensions, so the lander is drawn two metres tall', path,
        turn: facing(r, 'quaternion'), push: (k) => { const f = thrust?.[k]; return f && opposite(f, most) }, touching: (k) => k === path.length - 1 && path[k]![2] < 0.05,
        shape: { kind: 'lander', radius: 1, height: 2 }, spine: [[0, 0, 0], [0, 0, 2]], tall: 2,
      }],
      planDots: ((r.plan && vectors(r.plan.telemetry, 'position_m')) ?? []).map((p) => from(p)!), start: from(r.scenario.initial?.position_m), target: [0, 0, 0], ground: { slope: 0 },
      glideHalfAngleDeg: r.scenario.limits?.glide_slope_half_angle_deg ?? undefined, ...EXHAUST,
    }
  },
  touchdown(r, path) {
    const { lander, ground } = r.scenario
    if (!lander?.legs) return
    const thrust = r.telemetry.thrust_n as number[] | undefined
    const [height, soles] = [lander.body_height_m, lander.centre_of_mass_height_m]
    return {
      craft: [{
        label: 'Lander', path, turn: facing(r, 'quaternion'), push: (k) => opposite([0, 0, thrust?.[k] ?? 0], lander.max_thrust_n), touching: touches(r),
        shape: { kind: 'legged', radius: lander.body_radius_m, height, soles, footprint: lander.legs.footprint_radius_m, foot: lander.legs.foot_radius_m, stroke: (r.telemetry.stroke_m as number[][]) ?? [] },
        spine: [[0, 0, -soles], [0, 0, height / 2]], tall: soles + height / 2,
      }],
      ground: { slope: ((ground?.slope_deg ?? 0) * Math.PI) / 180 }, ...EXHAUST,
    }
  },
  docking(r) {
    const { chaser, target, mechanism: ring } = r.scenario
    const paths = (['chaser', 'target'] as const).map((k) => vectors(r.telemetry, `${k}_position_m`) as P[] | undefined)
    if (!paths[0] || !paths[1] || !chaser || !target || !ring) return
    const force = vectors(r.telemetry, 'force_n')
    const stroke = r.telemetry.stroke_m as number[]
    const sized = { tag: 'Size Calculated', tagNote: 'The run records where the docking port is. The body is the even cylinder that has the recorded mass and inertia' }
    const spine = (half: number): [P, P] => [[-half, 0, 0], [half, 0, 0]]
    const [a, b] = [cylinder(chaser), cylinder(target)]
    return {
      craft: [
        { key: 'chaser', label: 'Chaser', ...sized, path: paths[0], turn: facing(r, 'chaser_quaternion'), spine: spine(a.half), tall: a.half * 2,
          push: (k) => { const f = force?.[k]; return f && opposite(f, Math.hypot(...f) * (chaser.max_force_n / Math.max(...f.map(Math.abs)))) },
          shape: { kind: 'port', ...a, port: chaser.port_m, ring: { radius: ring.ring_radius_m, reach: stroke.map((s) => chaser.port_m + ring.travel_m - s), latched: (r.telemetry.latched as boolean[]) ?? [] } } },
        { key: 'target', label: 'Target', ...sized, path: paths[1], turn: facing(r, 'target_quaternion'), spine: spine(b.half), tall: b.half * 2, shape: { kind: 'port', ...b, port: -target.port_m } },
      ],
      pushLabel: 'Exhaust', pushNote: "Leaves opposite to the thrusters' recorded force. Its length is their share of the most they can do",
    }
  },
  rendezvous(r, path) {
    const dv = vectors(r.telemetry, 'delta_v_m_s') ?? []
    const most = Math.max(...dv.map((v) => Math.hypot(...v)))
    return {
      craft: [{ label: 'Chaser', path, turn: () => STILL, shape: { kind: 'point' }, spine: [[0, 0, 0], [0, 0, 0]], tall: 0 }],
      target: [0, 0, 0], up: r.frame === 'LVLH_ROTATING' ? -1 : 1, orbitPlane: true,
      burns: dv.flatMap((v, k) => { const n = Math.hypot(...v); return n > 0 ? [{ k, at: path[k]!, dir: v.map((x) => x / n) as P, share: n / most }] : [] }),
      pushLabel: 'Burn', pushNote: 'The way the velocity changes. Its length is its share of the largest burn',
    }
  },
}

export function sceneOf(r: RunRecord): Scene | undefined {
  // Landings are drawn about their target, wherever that is in the recorded frame.
  const origin: number[] = (r.problem === 'landing' || r.problem === 'attitude_landing') ? (r.scenario.target?.position_m ?? [0, 0, 0]) : [0, 0, 0]
  const from = (p?: number[]) => (p?.length === 3 ? (p.map((v, i) => v - origin[i]!) as P) : undefined)
  const raw = r.telemetry.position_m && !vectors(r.telemetry, 'position_m') ? undefined : (vectors(r.telemetry, 'position_m') ?? [])
  const parts = raw && PROBLEMS[r.problem]?.(r, raw.map((p) => from(p)!), from)
  if (!parts) return
  const flown = parts.craft.flatMap((c) => c.path)
  const all = [...flown, ...[parts.start, parts.target].filter((p) => !!p), ...(parts.ground ? [[0, 0, 0] as P] : [])]
  if (!all.length) return
  const lo = [0, 1, 2].map((i) => all.reduce((m, p) => Math.min(m, p[i]!), Infinity))
  const hi = [0, 1, 2].map((i) => all.reduce((m, p) => Math.max(m, p[i]!), -Infinity))
  const tall = Math.max(...parts.craft.map((c) => c.tall))
  return {
    plan: [], planDots: [], burns: [], up: 1, orbitPlane: false, ...parts,
    centre: lo.map((v, i) => (v + hi[i]!) / 2) as P, size: Math.max(1, tall * 1.5, ...hi.map((v, i) => v - lo[i]!)), top: hi[2]!,
  }
}
