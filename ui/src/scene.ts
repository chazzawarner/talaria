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
  /** Modelled craft about their centres of mass, with their moving parts at each row. `soles` are below it. */
  | { kind: 'model'; model: 'blue_ghost'; soles: number; stroke: number[][]; padTilt: number[][]; rcs: number[][]; main: number[] }
  | ({ kind: 'model'; model: 'crew_dragon' } & Ringed)
  | ({ kind: 'model'; model: 'orion' } & Ringed)
  /** Starship with a docking port on its nose: x out of it, z out of its belly. */
  | { kind: 'model'; model: 'starship_with_port'; port: P; jets: Jet[]; firing: number[][] }
  | { kind: 'model'; model: 'iss'; port: P }
  /** Arms round its x axis, and how each of their joints is bent, one arm after another. */
  | { kind: 'model'; model: 'clearspace_1'; jets: Jet[]; firing: number[][]; arms: Arm[]; bends: number[][] }
  /** `middle` is that of its box from its centre of mass. */
  | { kind: 'model'; model: 'proba_1'; middle: P }
  /** `low` is how far the bottom of its skirt is below the centre of mass. Flaps turn about `hinges` as they fold away from the belly; each engine swivels about x, then y. */
  | { kind: 'model'; model: 'starship'; low: number; hinges: P[]; folds: number[][]; pivots: P[]; swivel: number[][]; throttle: number[][] }
  /** Starship as it docks: x out of the side that docks, z out of the nose, about a point `low` above its skirt. Liquids and `tanks`
   *  are in heights over the skirt. A tanker has `gear`: probes, and lines that reach across once `locked`. */
  | { kind: 'model'; model: 'starship_in_orbit'; low: number; port: number; connection: number; jets: Jet[]; firing: number[][]; tanks: Tank[]; kg: number[][]; middle: number[][]; flow: number[][]; gear?: { probes: number[][]; tilt: number[][]; latched: number[]; locked: number[] } }
  /** A stage about its centre of mass. `thrust` is each engine's, of at most `most`; `bridles` are the ends of those still holding the rover. */
  | { kind: 'model'; model: 'sky_crane'; jets: Jet[]; most: number; thrust: number[][]; bridles: (k: number) => P[] }
  /** The rover about its body, and how far each part of its legs has turned since they were `folded`. */
  | { kind: 'model'; model: 'perseverance'; folded: number; legs: number[][] }
  | { kind: 'point' }
/** What carries the soft capture ring: x out of its port. */
export type Ringed = { port: number; jets: Jet[]; firing: number[][]; ring: number[][]; tilt: number[][]; latched: number[]; hooked: number[] }
/** An arm in the plane `around` degrees from y towards z. Its links run on from its root, each turned outwards by its joint. */
export type Arm = { name: string; around: number; forward: number; outward: number; links: number[] }
/** An upright tank, and how much a metre of its liquid's depth weighs. */
export type Tank = { bottom: number; top: number; radius: number; kgPerM: number }
/** A thruster in body axes, and the way its exhaust goes. */
export type Jet = { position_m: P; exhaust: P }
/** One of the modelled shapes. */
export type Model<M extends string> = Extract<Shape, { kind: 'model'; model: M }>
export type Craft = {
  key?: 'chaser' | 'target' | 'stage' | 'rover'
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
  /** How far from that line still counts, as a share of its length. */
  girth?: number
  tall: number
  /** How far off the camera starts in orbit, in lengths of the craft. 2.3 if none. */
  away?: number
  /** What the camera follows, in body axes. The centre of mass if none. */
  eye?: P | ((k: number) => P)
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
  /** It falls by `slope`, in radians, towards `downhill`, in radians from the first axis to the second. */
  ground?: { slope: number; downhill?: number }
  /** A real place, drawn from images of it, with the light it has there. */
  site?: { radius: number } & (
    /** A launch tower whose arms point along `bearing`, their pads at `rail` and pushed down by `give`. */
    | { name: 'starbase'; bearing: number; rail: number; along: number; give: number[][] }
    | { name: 'blue_ghost_m1'; altitude: number[]; firing: (k: number) => number }
    /** `firing` is the most any engine gives, as a share of the most it can. */
    | { name: 'jezero'; firing: (k: number) => number }
    /** Over a planet, seen from axes that turn with the orbit: how far round it is at each row. */
    | { name: 'earth_orbit'; orbit: number; round: number[] }
  )
  /** A grid through the target where there is no ground. */
  orbitPlane: boolean
  /** Changes of velocity, where they happened. */
  burns: { k: number; at: P; dir: P; share: number }[]
  pushLabel?: string
  pushNote?: string
  /** The ropes between two craft. */
  ropeNote?: string
  /** What is drawn over the hull to show the propellant inside. */
  liquidNote?: string
  /** Where a craft is drawn with a mark once it has latched. */
  latchNote?: string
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

const [X, Y] = [new Vector3(1, 0, 0), new Vector3(0, 1, 0)]
const radians = (deg = 0) => (deg * Math.PI) / 180
/** How an engine is turned by its recorded swivel, two angles for each: about x first, then y. */
export const swivelled = (swivel: number[] | undefined, engine: number) =>
  new Quaternion().setFromAxisAngle(Y, radians(swivel?.[2 * engine + 1])).multiply(new Quaternion().setFromAxisAngle(X, radians(swivel?.[2 * engine])))
/** How a flap is turned by its recorded fold. */
export const folded = (hinge: P, fold?: number) => new Quaternion().setFromAxisAngle(new Vector3(...hinge), radians(fold))
/** Where the stand-in lander's nozzle swivels and where it ends, as shares of its height. */
export const STAND_IN = { top: 0.42, end: 0.2 }

/** How far each part of a rover's leg, as recorded from folded, has turned from down, in radians. The recorded order is rocker, front, rear and bogie, left and then right. */
export const fromDown = (row: number[] | undefined, folded: number) => ['left', 'right'].flatMap((side, i) =>
  ([['rocker', 0], ['front', 1], ['rear', -1], ['bogie', 1]] as const).map(([part, way], j) => ({ name: `${part}_${side}`, turn: radians((row?.[4 * i + j] ?? way * folded) - way * folded) })))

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

type Look = Pick<Craft, 'shape' | 'spine' | 'girth' | 'tall' | 'tag' | 'tagNote' | 'eye' | 'away'>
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
      return { shape: { kind: 'port', radius: visual.body_radius_m, half, port, ring }, spine: [[-half, 0, 0], [half, 0, 0]], girth: 0.3, tall: half * 2 }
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
  orbital_docking(r) {
    const { chaser, target, orbit } = r.scenario
    const path = vectors(r.telemetry, 'chaser_position_m') as P[] | undefined
    if (!path || !chaser || !target || !orbit) return
    const rows = <T,>(key: string) => (r.telemetry[key] as T[] | undefined) ?? []
    const ringed = (): Ringed => ({ port: chaser.port_m, jets: chaser.thrusters.layout, firing: rows('thruster_share'), ring: rows('ring_m'), tilt: rows('ring_tilt_deg'), latched: rows('latched'), hooked: rows('hooked') })
    const [dragon, orion] = [chaser.visual === 'crew_dragon', chaser.visual === 'orion']
    const comer: Look = dragon ? { shape: { kind: 'model', model: 'crew_dragon', ...ringed() }, spine: [[-3.6, 0, 0], [chaser.port_m, 0, 0]], girth: 0.25, tall: 8.1, eye: [chaser.port_m, 0, 0] }
      : orion ? {
        shape: { kind: 'model', model: 'orion', ...ringed() }, spine: [[-3.4, 0, 0], [chaser.port_m, 0, 0]], girth: 0.3, tall: 8.2, eye: [chaser.port_m, 0, 0], away: 3.4,
        tag: 'Planned, Not Flown', tagNote: 'Artemis III is planned for 2027. Orion is drawn from photographs of earlier flights, with a docking port copied from Crew Dragon. Which way its thrusters point is chosen',
      } : UNSIZED
    // Its modules, not the truss: the line has to be near what is under the pointer.
    const goal: Look = target.visual === 'iss' ? { shape: { kind: 'model', model: 'iss', port: target.port_m }, spine: [[-32, 0, 0], [target.port_m[0], 0, 0]], girth: 0.06, tall: 109 }
      : target.visual === 'starship' ? {
        shape: { kind: 'model', model: 'starship_with_port', port: target.port_m, jets: target.thrusters?.layout ?? [], firing: rows('target_thruster_share') },
        spine: [[target.port_m[0] - 52.6, 0, 0], target.port_m], girth: 0.09, tall: 52.6,
        tag: 'Port Invented', tagNote: "NASA's pictures show an ordinary Starship with Orion at the tip of its nose. The port's size and place are guesses, and so are where the thrusters are and how strong",
      } : UNSIZED
    const modelled = dragon || orion
    const turning = Math.sqrt(orbit.mu_m3_s2 / orbit.radius_m ** 3)
    const met = r.results.contact_time_s ?? r.time.at(-1)!
    return {
      craft: [
        { key: 'chaser', label: dragon ? 'Crew Dragon' : orion ? 'Orion' : 'Chaser', path, turn: facing(r, 'chaser_quaternion'), ...comer },
        { key: 'target', label: target.visual === 'iss' ? 'Space Station' : target.visual === 'starship' ? 'Starship' : 'Target', path: path.map((): P => [0, 0, 0]), turn: facing(r, 'target_quaternion'), ...goal },
      ],
      up: -1,
      site: Math.abs(orbit.mu_m3_s2 / 3.986e14 - 1) < 0.001 ? { name: 'earth_orbit', radius: 6371000, orbit: orbit.radius_m, round: r.time.map((t) => (t - met) * turning) } : undefined,
      ...(modelled ? { latchNote: 'A mark round the ring from soft capture, and a second round the port once the hooks have closed. Neither is part of the craft', pushLabel: 'Exhaust', pushNote: 'Drawn from each thruster for the share of time it fired since the row before. Its look is invented: in a vacuum it can hardly be seen' } : {}),
    }
  },
  orbital_refuelling(r) {
    const { ship, orbit, mechanism } = r.scenario
    const path = vectors(r.telemetry, 'chaser_position_m') as P[] | undefined
    if (!path || !ship || !orbit || !mechanism) return
    const rows = <T,>(key: string) => (r.telemetry[key] as T[] | undefined) ?? []
    const low = ship.centre_of_mass_m
    const modelled = ship.visual === 'starship'
    const tanks: Tank[] = [ship.oxygen, ship.methane].map((t) => ({ bottom: t.bottom_m, top: t.top_m, radius: t.radius_m, kgPerM: t.density_kg_m3 * Math.PI * t.radius_m ** 2 }))
    const look = (key: 'chaser' | 'target'): Look => modelled ? {
      shape: {
        kind: 'model', model: 'starship_in_orbit', low, port: ship.port_m, connection: ship.connection_m, jets: ship.thrusters.layout, firing: rows(`${key}_thruster_share`),
        tanks, kg: rows(`${key}_propellant_kg`), middle: rows(`${key}_liquid_m`), flow: rows('flow_kg_s'),
        gear: key === 'chaser' ? { probes: rows('probes_m'), tilt: rows('probes_tilt_deg'), latched: rows('latched'), locked: rows('locked') } : undefined,
      },
      spine: [[0, 0, -low], [0, 0, 52.1 - low]], girth: 0.09, tall: 52.1, eye: [ship.port_m, 0, 0], away: 3,
    } : UNSIZED
    const turning = Math.sqrt(orbit.mu_m3_s2 / orbit.radius_m ** 3)
    const met = r.results.contact_time_s ?? r.time.at(-1)!
    const planned = modelled ? { tag: 'Planned, Not Flown', tagNote: 'No ship has filled another in orbit yet. The ships are drawn from photographs. The probes and lines follow an animation by SpaceX, and their sizes are guesses. Where the thrusters are, and how strong, is chosen' } : {}
    return {
      craft: [
        { key: 'chaser', label: modelled ? 'Tanker' : 'Chaser', path, turn: facing(r, 'chaser_quaternion'), ...look('chaser'), ...planned },
        { key: 'target', label: modelled ? 'Starship' : 'Target', path: path.map((): P => [0, 0, 0]), turn: facing(r, 'target_quaternion'), ...look('target') },
      ],
      up: -1,
      site: Math.abs(orbit.mu_m3_s2 / 3.986e14 - 1) < 0.001 ? { name: 'earth_orbit', radius: 6371000, orbit: orbit.radius_m, round: r.time.map((t) => (t - met) * turning) } : undefined,
      ...(modelled ? {
        liquidNote: 'Drawn over the hull at the recorded height and depth, with a line where it flows from ship to ship. The tanks have flat ends here, where the real ones are domed',
        latchNote: 'A mark round each probe from capture, and round the two propellant lines once the ships are locked together. None is part of the craft',
        pushLabel: 'Exhaust', pushNote: 'Drawn from each thruster for the share of time it fired since the row before. Its look is invented, and larger than life: in a vacuum it can hardly be seen',
      } : {}),
    }
  },
  orbital_capture(r) {
    const { chaser, target, orbit } = r.scenario
    const path = vectors(r.telemetry, 'chaser_position_m') as P[] | undefined
    if (!path || !chaser || !target || !orbit) return
    const rows = <T,>(key: string) => (r.telemetry[key] as T[] | undefined) ?? []
    const [servicer, proba] = [chaser.visual === 'clearspace_1', target.visual === 'proba_1']
    const arms: Arm[] = chaser.arms.flatMap((a: { name: string; around_deg: number[]; forward_m: number; outward_m: number; links: { length_m: number }[] }) =>
      a.around_deg.map((around) => ({ name: a.name, around, forward: a.forward_m, outward: a.outward_m, links: a.links.map((l) => l.length_m) })))
    const middle = target.centre_of_mass_m.map((v: number) => -v) as P
    const half = target.size_m[0] / 2
    const comer: Look = servicer ? {
      shape: { kind: 'model', model: 'clearspace_1', jets: chaser.thrusters.layout, firing: rows('thruster_share'), arms, bends: rows('arm_deg') },
      spine: [[-0.9, 0, 0], [chaser.deck_m, 0, 0]], girth: 0.7, tall: 3.9, eye: [chaser.deck_m + half, 0, 0], away: 1.9,
      tag: 'Planned, Not Flown', tagNote: "ClearSpace-1 is to fly in 2030 and is not built yet. It is drawn from ESA's pictures. The lengths and joints of its arms, and where its thrusters are and how strong, are chosen",
    } : UNSIZED
    const goal: Look = proba ? {
      shape: { kind: 'model', model: 'proba_1', middle }, spine: [[middle[0] - half, middle[1], middle[2]], [middle[0] + half, middle[1], middle[2]]], girth: 0.5, tall: target.size_m[0],
      tag: 'Tumble Invented', tagNote: "How PROBA-1 turns is not published. The rate is the most that the mission is designed for, and the line it turns about is chosen. The craft is drawn from ESA's pictures, and the size of its launch ring is a guess",
    } : UNSIZED
    const turning = Math.sqrt(orbit.mu_m3_s2 / orbit.radius_m ** 3)
    const met = r.results.touched_s ?? r.time.at(-1)!
    return {
      craft: [
        { key: 'chaser', label: servicer ? 'ClearSpace-1' : 'Chaser', path, turn: facing(r, 'chaser_quaternion'), ...comer },
        { key: 'target', label: proba ? 'PROBA-1' : 'Target', path: path.map((): P => [0, 0, 0]), turn: facing(r, 'target_quaternion'), ...goal },
      ],
      up: -1,
      site: Math.abs(orbit.mu_m3_s2 / 3.986e14 - 1) < 0.001 ? { name: 'earth_orbit', radius: 6371000, orbit: orbit.radius_m, round: r.time.map((t) => (t - met) * turning) } : undefined,
      ...(servicer ? { pushLabel: 'Exhaust', pushNote: 'Drawn from each thruster for the share of time it fired since the row before. Its look is invented: in a vacuum it can hardly be seen' } : {}),
    }
  },
  tower_catch(r, path) {
    const { ship, tower } = r.scenario
    if (!ship || !tower) return
    const rows = (key: string) => (r.telemetry[key] as number[][] | undefined) ?? []
    const { forward, aft } = ship.shape
    const low = ship.centre_of_mass_m
    const long = ship.shape.length_m
    const modelled = ship.visual === 'starship'
    // A flap on the other side is a mirror image, so it turns the other way about the mirrored line.
    const hinges = [forward, aft].flatMap(({ hinge_along: [x, y, z] }) => { const n = Math.hypot(x, y, z); return [[x / n, y / n, z / n], [-x / n, y / n, -z / n]] as P[] })
    const look: Look = modelled ? {
      shape: { kind: 'model', model: 'starship', low, hinges, folds: rows('flap_deg'), pivots: ship.engines.positions_m.map(([x, y]: number[]) => [x, y, ship.engines.pivot_height_m]), swivel: rows('gimbal_deg'), throttle: rows('throttle') },
      spine: [[0, 0, -low], [0, 0, long - low]], girth: 0.16, tall: long, eye: [0, 0, long / 2 - low],
    } : UNSIZED
    return {
      craft: [{ label: 'Starship', path, turn: facing(r, 'quaternion'), ...look }],
      site: { name: 'starbase', radius: 6371000, bearing: tower.bearing_deg, rail: tower.rail_height_m, along: tower.catch_m, give: rows('arm_travel_m') },
      ...(modelled ? { pushLabel: 'Exhaust', pushNote: 'Leaves each engine the way it is recorded to point. Its length is the throttle. Its look is invented' } : {}),
    }
  },
  sky_crane(r, path) {
    const { stage, rover, ground } = r.scenario
    const under = vectors(r.telemetry, 'rover_position_m') as P[] | undefined
    if (!stage || !rover || !under || !ground) return
    const rows = <T,>(key: string) => (r.telemetry[key] as T[] | undefined) ?? []
    const [turn, roverTurn, thrust, cut] = [facing(r, 'quaternion'), facing(r, 'rover_quaternion'), rows<number[]>('thrust_n'), rows<number | boolean>('bridles_cut')]
    /** A place in the world, from the stage and along its axes. */
    const seen = (p: Vector3, k: number) => p.sub(new Vector3(...path[k]!)).applyQuaternion(turn(k).invert()).toArray() as P
    const [modelled, drawn] = [stage.visual === 'sky_crane', rover.visual === 'perseverance']
    const most = stage.engines.most_n as number
    const cutAt = r.results.cut_s ?? Infinity
    const high = rover.body_height_m as number
    // Between the two while they fly together, and then the stage as it leaves.
    const eye = (k: number) => seen(new Vector3(...path[k]!).lerp(new Vector3(...under[k]!), 0.5 * Math.min(1, Math.max(0, 1 - (r.time[k]! - cutAt) / 3))), k)
    // The images are of one place, which slopes as the real rover came to stand. Any other slope has only a grid.
    const there = drawn && ground.slope_deg === 1.2 && ground.downhill_deg === 40
    return {
      craft: [
        { key: 'stage', label: 'Descent Stage', path, turn, ...(modelled ? {
          shape: { kind: 'model', model: 'sky_crane', jets: stage.engines.layout, most, thrust, bridles: (k) => (cut[k] ? [] : rover.eyes_m.map(([x, y, z]: P) => seen(new Vector3(x, y, z - high).applyQuaternion(roverTurn(k)).add(new Vector3(...under[k]!)), k))) },
          spine: [[-1.2, 0, 0], [1.2, 0, 0]] as [P, P], girth: 0.5, tall: 3, eye,
          tag: 'Detail Judged By Eye', tagNote: "Both craft are drawn from NASA's photographs. The engines' places are measured from a drawing of Curiosity's stage. Its boxes, pipes and antennas are guesses. NASA's and JPL's marks are left out",
        } : UNSIZED) },
        { key: 'rover', label: drawn ? 'Perseverance' : 'Rover', path: under, turn: roverTurn, ...(drawn ? {
          shape: { kind: 'model', model: 'perseverance', folded: rover.legs.stowed_deg, legs: rows('leg_deg') }, spine: [[-1.2, 0, 0], [1.2, 0, 0]] as [P, P], girth: 0.5, tall: 3,
        } : UNSIZED) },
      ],
      target: [0, 0, 0],
      ...(there ? { site: { name: 'jezero', radius: 3391936, firing: (k) => Math.max(0, ...(thrust[k] ?? [])) / most } } : { ground: { slope: radians(ground.slope_deg), downhill: radians(90 - ground.downhill_deg) } }),
      ...(modelled ? {
        ropeNote: 'Drawn straight from the stage to the rover until the row where they are cut. What then hangs from the stage, and the cable for power and data, are not simulated',
        pushLabel: 'Exhaust', pushNote: 'Its length is the recorded thrust of each engine. Its look is invented: burnt hydrazine can hardly be seen',
      } : {}),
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
