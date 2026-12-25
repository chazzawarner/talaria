/** What a record puts in 3D: craft, ground, arrows. Each problem fills in the same few things, so the view
 *  itself knows nothing about landing. All of it is recorded, or says where it is not. */
import { Quaternion, Vector3 } from 'three'
import type { RunRecord } from './record'
import { engine, pointing, vectors } from './signals'
import { aimPoint, landingSites, type Site } from './sites'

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
  /** A modelled lander about its centre of mass: `soles` below it, with its moving parts at each row. */
  | { kind: 'model'; model: 'blue_ghost'; soles: number; stroke: number[][]; padTilt: number[][]; rcs: number[][]; main: number[] }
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
  /** Plans changed in flight, and which one was being flown at a row. They stand in for `plan`. */
  plans?: { paths: P[][]; at: (k: number) => number }
  start?: P
  target?: P
  centre: P
  size: number
  top: number
  /** Which way along the third axis is up on screen. */
  up: 1 | -1
  ground?: { slope: number }
  /** A real place, drawn from its own images and measured heights. */
  site?: { name: 'blue_ghost_m1'; radius: number; altitude: number[]; firing: (k: number) => number }
  /** A grid through the target where there is no ground. */
  orbitPlane: boolean
  /** Changes of velocity, where they happened. */
  burns: { k: number; at: P; dir: P; share: number }[]
  pushLabel?: string
  pushNote?: string
  glideHalfAngleDeg?: number
  /** Where it was meant to land, and each change of that. It is marked in place of the target. */
  sites?: Site[]
  /** How far from there it may come down, and how the ground lies: metres up for each metre east and north. */
  landing?: { radius: number; rises: [number, number] }
  /** The place in space it is heading for. */
  aim?: (k: number) => P | undefined
  /** A cone from a craft's port that another must be inside to come closer. */
  corridor?: { on: Craft; from: P; radius: number; slope: number; long: number }
}

/** Where the stand-in lander's nozzle swivels and where it ends, as shares of its height. */
export const STAND_IN = { top: 0.42, end: 0.2 }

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

type Look = Pick<Craft, 'shape' | 'spine' | 'tall' | 'tag' | 'tagNote'>
const POINT: Look = { shape: { kind: 'point' }, spine: [[0, 0, 0], [0, 0, 0]], tall: 0 }
/** A size is recorded or there is none. It is never guessed. */
const UNSIZED: Look = { ...POINT, tag: 'Size Not Recorded', tagNote: 'The run does not say how big it is, so only its position is marked' }
const lander = (visual?: { body_radius_m: number; body_height_m: number }): Look => {
  if (!visual) return UNSIZED
  const { body_radius_m: radius, body_height_m: height } = visual
  return { shape: { kind: 'lander', radius, height }, spine: [[0, 0, 0], [0, 0, height]], tall: height }
}

/** One plan is drawn as it was tracked. Several are drawn whole, each on its own. */
const plansOf = (r: RunRecord, from: (p?: number[]) => P | undefined): Pick<Scene, 'plan' | 'plans'> => {
  const started = r.telemetry.plan_start_s as number[] | undefined
  if (!r.plans || !started) return { plan: (vectors(r.telemetry, 'reference_position_m') ?? []).map((p) => from(p)!) }
  const starts = r.plans.map((p) => p.start)
  // The last metres straight down belong to no plan of guidance's, so the last one stays.
  return { plan: [], plans: { paths: r.plans.map((p) => p.path.map((q) => from(q)!)), at: (k) => starts.findLastIndex((s) => s <= started[k]! + 1e-9) } }
}

/** Only when there was a change: otherwise the target says it. */
const moving = (r: RunRecord) => { const s = landingSites(r); return s.length > 1 ? s : undefined }

type Parts = Pick<Scene, 'craft'> & Partial<Scene>
const PROBLEMS: Record<string, (r: RunRecord, path: P[], from: (p?: number[]) => P | undefined) => Parts | undefined> = {
  landing(r, path, from) {
    const force = vectors(r.telemetry, 'applied_force_n')
    const most = engine(r)?.max_thrust_n ?? 0
    const up = pointing(r)
    return {
      craft: [{
        ...lander(r.vehicle?.visual), label: 'Lander', tag: 'Attitude Calculated', tagNote: 'The run records no attitude, so the lander is drawn pointing along its recorded thrust', path,
        turn: (k) => new Quaternion().setFromUnitVectors(UP, new Vector3(...up[k]!)), push: (k) => { const f = force?.[k]; return f && opposite([0, 0, Math.hypot(...f)], most) },
        // Ground contact ends this kind of run, so only the last row can be touching.
        touching: (k) => k === path.length - 1 && path[k]![2] < 0.05,
      }],
      ...plansOf(r, from), sites: moving(r), start: from(r.scenario.initial?.position_m), target: [0, 0, 0], ground: { slope: 0 },
      glideHalfAngleDeg: r.scenario.constraints?.glide_slope_half_angle_deg ?? undefined, ...EXHAUST,
    }
  },
  attitude_landing(r, path, from) {
    const thrust = vectors(r.telemetry, 'thrust_n')
    const most = engine(r)?.max_thrust_n ?? 0
    return {
      craft: [{
        ...lander(r.scenario.lander?.visual), label: 'Lander', path,
        turn: facing(r, 'quaternion'), push: (k) => { const f = thrust?.[k]; return f && opposite(f, most) }, touching: (k) => k === path.length - 1 && path[k]![2] < 0.05,
      }],
      planDots: ((r.plan && vectors(r.plan.telemetry, 'position_m')) ?? []).map((p) => from(p)!), start: from(r.scenario.initial?.position_m), target: [0, 0, 0], ground: { slope: 0 },
      glideHalfAngleDeg: r.scenario.limits?.glide_slope_half_angle_deg ?? undefined, ...EXHAUST,
    }
  },
  touchdown(r, path) {
    const { lander: body, ground } = r.scenario
    if (!body?.legs) return
    const thrust = r.telemetry.thrust_n as number[] | undefined
    const [height, soles] = [body.body_height_m, body.centre_of_mass_height_m]
    return {
      craft: [{
        label: 'Lander', path, turn: facing(r, 'quaternion'), push: (k) => opposite([0, 0, thrust?.[k] ?? 0], body.max_thrust_n), touching: touches(r),
        shape: { kind: 'legged', radius: body.body_radius_m, height, soles, footprint: body.legs.footprint_radius_m, foot: body.legs.foot_radius_m, stroke: (r.telemetry.stroke_m as number[][]) ?? [] },
        spine: [[0, 0, -soles], [0, 0, height / 2]], tall: soles + height / 2,
      }],
      ground: { slope: ((ground?.slope_deg ?? 0) * Math.PI) / 180 }, ...EXHAUST,
    }
  },
  lunar_landing(r, path) {
    const { lander: body, place } = r.scenario
    const n = path.length
    if (!body?.legs || !place) return
    const [soles, high] = [body.centre_of_mass_height_m, 2.5]
    const modelled = body.visual === 'blue_ghost'
    // The images are of one place. Anywhere else has no ground to show.
    const there = place.latitude_deg === 18.5623 && place.longitude_deg === 61.8103
    const rows = <T,>(key: string, none: T) => (r.telemetry[key] as T[] | undefined) ?? Array<T>(n).fill(none)
    return {
      craft: [{
        label: 'Blue Ghost', path, turn: facing(r, 'quaternion'), touching: touches(r),
        ...(modelled ? { shape: { kind: 'model', model: 'blue_ghost', soles, stroke: rows('stroke_m', []), padTilt: rows('pad_tilt_deg', []), rcs: rows('rcs_share', []), main: rows('main_share', 0) }, spine: [[0, 0, -soles], [0, 0, high - soles]] as [P, P], tall: high } : UNSIZED),
      }],
      sites: landingSites(r), aim: (k) => aimPoint(r, k), landing: { radius: r.scenario.gates.miss_m, rises: [r.scenario.ground.rises_east, r.scenario.ground.rises_north] },
      target: [0, 0, 0], site: there ? { name: 'blue_ghost_m1', radius: place.radius_m, altitude: rows('altitude_m', 0), firing: (k) => Math.max(0, ...rows<number[]>('rcs_share', [])[k]!) } : undefined,
      ...(modelled ? { pushLabel: 'Exhaust', pushNote: 'Drawn from each engine for the share of time it fired since the row before. Its look is invented: in a vacuum it can hardly be seen' } : {}),
    }
  },
  docking(r) {
    const { chaser, target, mechanism: ring } = r.scenario
    const paths = (['chaser', 'target'] as const).map((k) => vectors(r.telemetry, `${k}_position_m`) as P[] | undefined)
    if (!paths[0] || !paths[1] || !chaser || !target || !ring) return
    const force = vectors(r.telemetry, 'force_n')
    const stroke = r.telemetry.stroke_m as number[]
    const look = (visual: { body_radius_m: number; body_length_m: number } | undefined, port: number, ring?: Extract<Shape, { kind: 'port' }>['ring']): Look => {
      if (!visual) return UNSIZED
      const half = visual.body_length_m / 2
      return { shape: { kind: 'port', radius: visual.body_radius_m, half, port, ring }, spine: [[-half, 0, 0], [half, 0, 0]], tall: half * 2 }
    }
    const craft: Craft[] = [
        { key: 'chaser', label: 'Chaser', path: paths[0], turn: facing(r, 'chaser_quaternion'),
          push: (k) => { const f = force?.[k]; return f && opposite(f, Math.hypot(...f) * (chaser.max_force_n / Math.max(...f.map(Math.abs)))) },
          ...look(chaser.visual, chaser.port_m, { radius: ring.ring_radius_m, reach: stroke.map((s) => chaser.port_m + ring.travel_m - s), latched: (r.telemetry.latched as boolean[]) ?? [] }) },
        { key: 'target', label: 'Target', path: paths[1], turn: facing(r, 'target_quaternion'), ...look(target.visual, -target.port_m) },
    ]
    const { corridor, aim_error_m: off = [0, 0] } = r.scenario.control
    return {
      craft,
      // Where the chaser takes the port to be, which is what it steers by.
      ...(corridor && { corridor: { on: craft[1]!, from: [-target.port_m, ...off] as P, radius: corridor.radius_m, slope: corridor.slope, long: r.scenario.initial.range_m * 1.1 } }),
      pushLabel: 'Exhaust', pushNote: "Leaves opposite to the thrusters' recorded force. Its length is their share of the most they can do",
    }
  },
  rendezvous(r, path) {
    const dv = vectors(r.telemetry, 'delta_v_m_s') ?? []
    const most = Math.max(...dv.map((v) => Math.hypot(...v)))
    return {
      craft: [{ label: 'Chaser', path, turn: () => STILL, ...POINT }],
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
    // Exhaust leaves a body, so a craft that is only a point has none to explain.
    pushLabel: parts.craft[0]!.shape.kind === 'point' && !parts.burns ? undefined : parts.pushLabel,
    centre: lo.map((v, i) => (v + hi[i]!) / 2) as P, size: Math.max(1, tall * 1.5, ...hi.map((v, i) => v - lo[i]!)), top: hi[2]!,
  }
}

/** Room for the buttons above, for the words to the right, and for the legend in the corner. */
const EDGE = { left: 24, right: 135, top: 60, bottom: 24, legend: [264, 190] }
/** Where to hold a label whose place is out of the picture, and which way that place is. */
export function atEdge([x, y]: [number, number], behind: boolean, { width: w, height: h }: { width: number; height: number }): { at: [number, number]; turn: number } | undefined {
  if (!behind && x >= 0 && x <= w && y >= 0 && y <= h) return
  const sign = behind ? -1 : 1 // What is behind the camera projects to the opposite side.
  const [dx, dy] = [(x - w / 2) * sign, (y - h / 2) * sign]
  const reach = Math.min(dx ? (dx < 0 ? w / 2 - EDGE.left : w / 2 - EDGE.right) / Math.abs(dx) : Infinity, dy ? (dy < 0 ? h / 2 - EDGE.top : h / 2 - EDGE.bottom) / Math.abs(dy) : Infinity)
  const at: [number, number] = [w / 2 + dx * reach, h / 2 + dy * reach]
  if (at[0] < EDGE.legend[0]! && at[1] > h - EDGE.legend[1]!) at[0] = Math.min(EDGE.legend[0]!, w - EDGE.right)
  return { at, turn: Math.atan2(dy, dx) }
}
