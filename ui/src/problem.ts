/** The problem as a drawing: where it starts, where it must end, and the limits between. Nothing that was
 *  flown is in it, only the state the run began from. */
import { Vector3 } from 'three'
import type { RunRecord } from './record'
import { type Craft, type P, type Scene, sceneOf } from './scene'

export type Drawing = {
  start: P
  /** Metres a second. */
  velocity?: P
  target?: P
  arrival?: P
  /** Craft shown where they start, if the scenario says which way they face. */
  craft: Craft[]
  glideHalfAngleDeg?: number
  tiltDeg?: number
  /** Falls away towards +x, unless `downhill` says how far round from there. */
  slope?: number
  downhill?: number
  /** How far off the docking axis the ports may meet. */
  capture?: { from: P; to: P; radius: number }
  corridor?: Scene['corridor']
  /** A round world with its surface at the origin. */
  world?: number
  orbitPlane: boolean
  up: 1 | -1
  centre: P
  size: number
}
/** Which settings each thing drawn stands for, so that choosing a line of the problem marks it. */
export const STANDS_FOR = {
  start: /initial\.(position|altitude|downrange|range|lateral|clearance|above|along_m$)|flight\.hold_m/, velocity: /initial\.(velocity|speed|sink)/, target: /(target|final)\.position/, arrival: /(target|final)\.velocity/,
  glide: /glide_slope/, tilt: /\.(limits|constraints)\.max_tilt/, slope: /ground\.slope/, capture: /capture_limits\.lateral_m$/, corridor: /corridor\.(radius|slope)/,
}

const arms = (t: { bearing_deg: number; catch_m: number; rail_height_m: number }): P => { const b = (t.bearing_deg * Math.PI) / 180; return [Math.sin(b) * t.catch_m, Math.cos(b) * t.catch_m, t.rail_height_m] }

export function drawingOf(r: RunRecord): Drawing | undefined {
  const scene = sceneOf(r)
  if (!scene) return
  const s = r.scenario
  const start = scene.start ?? scene.craft[0]!.path[0]
  if (!start) return
  const moving = (v: unknown): P | undefined => (Array.isArray(v) && v.length === 3 && v.some((x) => x !== 0) ? (v as P) : undefined)
  const first = (key: string) => (r.telemetry[key] as number[][] | undefined)?.[0]
  const end = s.target?.position_m ? undefined : s.final
  // In orbit the other craft is what is aimed for, and at a tower the middle of its arms.
  const other = r.problem === 'docking' ? undefined : scene.craft.find((c) => c.key === 'target')?.path[0]
  const target = end?.position_m ? (end.position_m as P) : (scene.target ?? other ?? (s.tower ? arms(s.tower) : undefined))
  // Close enough to see, and their attitude is given.
  const craft = r.problem === 'docking' || r.problem === 'touchdown' || other || s.tower ? scene.craft.filter((c) => c.shape.kind !== 'point' && c.path[0]) : []
  const body = craft.flatMap((c) => c.spine.map((p) => new Vector3(...p).applyQuaternion(c.turn(0)).add(new Vector3(...c.path[0]!)).toArray() as P))
  const ports = r.problem === 'docking' && craft.length === 2
  const from: P = ports ? [-s.target.port_m, 0, 0] : [0, 0, 0]
  const all = [start, ...body, ...(target ? [target] : []), ...(scene.ground || scene.orbitPlane ? [[0, 0, 0] as P] : [])]
  const [lo, hi] = [Math.min, Math.max].map((pick) => [0, 1, 2].map((i) => pick(...all.map((p) => p[i]!)))) as [P, P]
  return {
    start, target, craft, orbitPlane: scene.orbitPlane, up: scene.up,
    velocity: moving(s.initial?.velocity_m_s ?? first('velocity_m_s')),
    arrival: moving(end?.velocity_m_s ?? s.target?.velocity_m_s),
    glideHalfAngleDeg: scene.glideHalfAngleDeg,
    tiltDeg: s.limits?.max_tilt_deg ?? s.constraints?.max_tilt_deg ?? undefined,
    slope: scene.ground?.slope, downhill: scene.ground?.downhill,
    capture: ports ? { from, to: [from[0] - s.initial.range_m, 0, 0], radius: s.capture_limits.lateral_m } : undefined,
    corridor: scene.corridor,
    world: s.place?.radius_m,
    centre: lo.map((v, i) => (v + hi[i]!) / 2) as P,
    size: Math.max(1, ...craft.map((c) => c.tall * 1.5), ...hi.map((v, i) => v - lo[i]!)),
  }
}
