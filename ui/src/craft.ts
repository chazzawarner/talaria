/** What the Craft page knows of a craft: its parts, what on it can be moved, and what can be marked on it.
 *  All of it comes from the record. What the record does not give is left out. */
import type { Description, Row } from './describe'
import type { RunRecord } from './record'
import { type Craft, type P, type Push, STAND_IN } from './scene'
import { label, naming } from './units'

export type Part = {
  /** The craft, then its place in the scenario: `chaser`, `chaser/mechanism`, `lander/rcs/3`. */
  id: string
  label: string
  rows: (Row & ReturnType<typeof naming>)[]
  parts: Part[]
}
const NAMES: Record<string, string> = { visual: 'Body', main: 'Main Engine', rcs: 'Thrusters', mechanism: 'Capture Ring' }
/** Where a scenario keeps a part's numbers beside the craft's own. */
const BELONGS: Record<string, string> = { body_radius_m: 'visual', body_height_m: 'visual', max_thrust_n: 'engine', engine_lag_s: 'engine', port_m: 'port' }
/** Said on its own in a docking, and carried by the chaser. In refuelling both ships are the one described. */
const CARRIED: Record<string, string[]> = { mechanism: ['chaser', 'ship'], bridles: ['stage'] }
/** What one of a numbered list is called. */
const ONE: Record<string, string> = { layout: 'Thruster', arms: 'Arm', links: 'Link' }
/** Said more plainly than the scenario's own names. */
const PLAINER: Record<string, string> = { delta_v_m_s: 'Velocity It Can Change', port_m: 'From Centre Of Mass', below_centre_m: 'Below Centre Of Mass' }

const named = (key: string) => { const n = naming(key); return { ...n, label: PLAINER[key] ?? n.label } }

export function partsOf(is: Description): Part[] {
  const roots: Part[] = []
  const child = (of: Part[], id: string, name: string) => {
    let found = of.find((p) => p.id === id)
    if (!found) of.push((found = { id, label: name, rows: [], parts: [] }))
    return found
  }
  for (const craft of is.craft) {
    const by = roots.find((p) => CARRIED[craft.name]?.includes(p.id))
    const root = child(by?.parts ?? roots, by ? `${by.id}/${craft.name}` : craft.name, NAMES[craft.name] ?? label(craft.name))
    for (const row of craft.values) {
      const path = row.path.split('.').slice(craft.name === 'vehicle' ? 1 : 2)
      const key = path.pop()!
      if (key === 'visual') continue // Which model draws it, not a fact about it.
      if (!path.length && BELONGS[key]) path.push(BELONGS[key]!)
      const at = path.reduce((p, name, i) => child(p.parts, `${p.id}/${name}`, /^\d+$/.test(name) ? `${path[i - 2] === 'engines' ? 'Engine' : ONE[path[i - 1]!] ?? p.label} ${Number(name) + 1}` : NAMES[name] ?? label(name)), root)
      if (key === 'positions_m' && Array.isArray(row.value)) {
        ;(row.value as number[][]).forEach((value, i) => child(at.parts, `${at.id}/${i}`, `Thruster ${i + 1}`).rows.push({ ...row, value, ...naming('position_m') }))
      } else at.rows.push({ ...row, ...named(key) })
    }
  }
  const worked = Object.entries(is.calculated)
  if (worked.length && roots[0]) child(roots[0].parts, `${roots[0].id}/calculated`, 'Calculated').rows.push(...worked.map(([key, value]) => ({ path: key, value, source: null, ...named(key) })))
  return roots
}

/** Which part of the drawing a part of the tree is: the same place, without the craft's name. */
export const drawn = (id: string) => id.split('/').slice(1).join('/')
export const rootOf = (id: string) => id.split('/')[0]!

export type Slider = { id: string; label: string; min: number; max: number; step: number; unit: string }
export type Hand = Record<string, number>
/** Everything the scenario says can move, between the limits it gives. */
export function sliders(r: RunRecord, c: Craft): Slider[] {
  const range = (id: string, name: string, min: number, max: number | undefined, unit: string, step?: number): Slider[] => (max === undefined ? [] : [{ id, label: name, min, max, step: step ?? (max - min) / 200, unit }])
  const { lander, chaser, mechanism } = r.scenario
  if (c.shape.kind === 'lander') {
    const engine = lander?.engine ?? r.vehicle?.engine
    if (!engine) return []
    return [
      ...range('thrust', 'Thrust', engine.min_thrust_n, engine.max_thrust_n, 'N'),
      ...range('swivel', 'Swivel', 0, engine.max_gimbal_deg, '°'),
      ...(engine.max_gimbal_deg === undefined ? [] : range('around', 'Swivel Direction', 0, 360, '°')),
    ]
  }
  if (c.shape.kind === 'legged') return [...range('thrust', 'Thrust', 0, lander.max_thrust_n, 'N'), ...range('legs', 'Legs', 0, lander.legs.travel_m, 'm')]
  // These engines are on or off, so their sliders have two places to stand.
  if (c.shape.kind === 'model' && c.shape.model === 'blue_ghost') return [...range('main', 'Main Engine', 0, lander.main.thrust_n, 'N', lander.main.thrust_n), ...range('rcs', 'Each Thruster', 0, lander.rcs.thrust_n, 'N', lander.rcs.thrust_n), ...range('legs', 'Legs', 0, lander.legs.travel_m, 'm')]
  if (c.shape.kind === 'model' && c.shape.model === 'sky_crane') return range('thrust', 'Each Engine', r.scenario.stage.engines.idle_n, c.shape.most, 'N')
  if (c.shape.kind === 'model' && c.shape.model === 'perseverance') return range('fold', 'Legs Folded', 0, c.shape.folded, '°')
  if (c.shape.kind === 'port' && c.shape.ring && chaser) return range('ring', 'Capture Ring', 0, mechanism?.travel_m, 'm')
  return []
}

/** The craft with its parts where a hand put them, in place of any row of the flight. */
export function moved(r: RunRecord, c: Craft, hand: Hand): Pick<Craft, 'shape'> & { push?: Push } {
  const s = c.shape
  const all = sliders(r, c)
  const at = (id: string) => { const of = all.find((x) => x.id === id); return of ? Math.min(of.max, Math.max(of.min, hand[id] ?? of.min)) : 0 }
  const share = (id: string) => at(id) / (all.find((x) => x.id === id)?.max || 1)
  const [tilt, round] = [at('swivel'), at('around')].map((v) => (v * Math.PI) / 180) as [number, number]
  const push = share('thrust') > 0 ? { dir: [Math.sin(tilt) * Math.cos(round), Math.sin(tilt) * Math.sin(round), -Math.cos(tilt)] as P, share: share('thrust') } : undefined
  const four = Array<number>(4).fill(at('legs'))
  if (s.kind === 'legged') return { shape: { ...s, stroke: [four] }, push }
  // By itself, with nothing on its bridles.
  if (s.kind === 'model' && s.model === 'sky_crane') return { shape: { ...s, thrust: [s.jets.map(() => at('thrust'))], bridles: () => [] } }
  if (s.kind === 'model' && s.model === 'perseverance') { const turned = s.folded - at('fold'); return { shape: { ...s, legs: [[0, turned, -turned, turned, 0, turned, -turned, turned]] } } }
  if (s.kind === 'model' && s.model === 'blue_ghost') return { shape: { ...s, stroke: [four], padTilt: [[]], main: [share('main')], rcs: [Array<number>(r.scenario.lander.rcs.positions_m.length).fill(share('rcs'))] } }
  if (s.kind === 'port' && s.ring) return { shape: { ...s, ring: { ...s.ring, reach: [s.port + r.scenario.mechanism.travel_m - at('ring')], latched: [false] } } }
  return { shape: s, push }
}

/** What can be marked on a craft, in the axes it is drawn in. */
export type Marks = {
  /** Exhaust leaves downwards, unless `out` says which way. */
  thrust: { part: string; at: P; out?: P }[]
  /** How far an engine can swivel, and about where. */
  swivel?: { at: P; angle: number }
  centre?: P
  /** Circles that meet the ground or the other craft. */
  contact: { at: P; radius: number; facing: 'z' | 'x' }[]
  sizes: { from: P; to: P; metres: number; name: string }[]
}
export function marks(r: RunRecord, c: Craft): Marks {
  const s = c.shape
  const { lander } = r.scenario
  if (s.kind === 'lander') {
    const [pivot, below, side] = [STAND_IN.top * s.height, lander?.engine?.below_centre_m as number | undefined, s.radius * 1.9]
    return {
      thrust: [{ part: 'engine', at: [0, 0, STAND_IN.end * s.height] }], contact: [],
      swivel: lander?.engine?.max_gimbal_deg === undefined ? undefined : { at: [0, 0, pivot], angle: lander.engine.max_gimbal_deg },
      // The engine's distance from the centre of mass is recorded, so one is placed from the other.
      centre: below === undefined ? undefined : [0, 0, pivot + below],
      sizes: [{ from: [side, 0, 0], to: [side, 0, s.height], metres: s.height, name: 'Height' }, { from: [-s.radius, -side, 0], to: [s.radius, -side, 0], metres: 2 * s.radius, name: 'Body Width' }],
    }
  }
  if (s.kind === 'legged') {
    const side = s.footprint + s.foot * 3
    return {
      thrust: [{ part: 'engine', at: [0, 0, -s.height / 2] }], centre: [0, 0, 0],
      contact: [0, 1, 2, 3].map((i) => ({ at: [s.footprint * Math.round(Math.cos((i * Math.PI) / 2)), s.footprint * Math.round(Math.sin((i * Math.PI) / 2)), -s.soles], radius: s.foot, facing: 'z' })),
      sizes: [
        { from: [-side, 0, -s.height / 2], to: [-side, 0, s.height / 2], metres: s.height, name: 'Body Height' }, { from: [side, 0, -s.soles], to: [side, 0, 0], metres: s.soles, name: 'Centre Of Mass Height' },
        { from: [-s.footprint, -side, -s.soles], to: [s.footprint, -side, -s.soles], metres: 2 * s.footprint, name: 'Foot To Foot' },
      ],
    }
  }
  if (s.kind === 'model' && s.model !== 'blue_ghost') {
    const o: P = [0, 0, 0]
    const jets = 'jets' in s ? s.jets.map((j, i) => { const n = Math.hypot(...j.exhaust); return { part: `${s.model === 'sky_crane' ? 'engines' : 'thrusters'}/layout/${i}`, at: j.position_m, out: j.exhaust.map((v) => v / n) as P } }) : []
    const from = (to: P, name: string) => ({ from: o, to, metres: Math.hypot(...to), name })
    const all: Marks = { thrust: jets, centre: o, contact: [], sizes: [] }
    const ring = r.scenario.mechanism?.ring_radius_m
    if (s.model === 'crew_dragon' || s.model === 'orion') return { ...all, contact: [{ at: [s.port, 0, 0], radius: ring, facing: 'x' }], sizes: [from([s.port, 0, 0], 'Centre Of Mass To Port')] }
    if (s.model === 'iss' || s.model === 'starship_with_port') return { ...all, contact: [{ at: s.port, radius: ring, facing: 'x' }], sizes: [from(s.port, 'Centre Of Mass To Port')] }
    if (s.model === 'starship_in_orbit') return { ...all, sizes: [from([s.port, 0, 0], 'Centre Of Mass To Port')] }
    if (s.model === 'clearspace_1') return { ...all, sizes: [from([r.scenario.chaser.deck_m, 0, 0], 'Centre Of Mass To Deck')] }
    if (s.model === 'sky_crane') {
      const a = s.jets[0]!.position_m
      const b = s.jets.find((j) => j.position_m[1] < 0)?.position_m
      if (!b) return all
      return { ...all, sizes: [{ from: a, to: b, metres: Math.hypot(...a.map((v, i) => v - b[i]!)), name: 'Engine To Engine' }] }
    }
    if (s.model === 'perseverance') {
      const { body_height_m: high, legs: g } = r.scenario.rover
      const [front, , rear] = g.wheels_ahead_m as P
      const wheels = [1, -1].flatMap((side) => (g.wheels_ahead_m as P).map((x): P => [x, side * g.wheels_out_m, -high]))
      const out = g.wheels_out_m * 1.4
      // Its recorded point is its body's centre of mass. Where that of the whole rover is follows from its legs, and is not recorded.
      return { ...all, centre: undefined, contact: wheels.map((at) => ({ at, radius: g.wheel_width_m / 2, facing: 'z' })), sizes: [{ from: [front, -out, -high], to: [rear, -out, -high], metres: front - rear, name: 'Front To Rear Wheel' }, { from: [rear * 1.35, -g.wheels_out_m, -high], to: [rear * 1.35, g.wheels_out_m, -high], metres: 2 * g.wheels_out_m, name: 'Wheel To Wheel' }] }
    }
    if (s.model === 'proba_1') {
      const [x, y, z] = (r.scenario.target.size_m as P).map((v) => v / 2 * 1.1) as P
      const [a, b, c] = s.middle
      return { ...all, sizes: [{ from: [a - x / 1.1, b - y, c - z], to: [a + x / 1.1, b - y, c - z], metres: r.scenario.target.size_m[0], name: 'Length' }, { from: [a - x, b - y / 1.1, c - z], to: [a - x, b + y / 1.1, c - z], metres: r.scenario.target.size_m[1], name: 'Width' }] }
    }
    const { engines, shape } = r.scenario.ship
    const side = shape.radius_m * 2.2
    const pivot = s.pivots.reduce((m, p) => m.map((v, i) => v + p[i]! / s.pivots.length) as P, o)
    return {
      ...all, thrust: s.pivots.map((p, i) => ({ part: `engines/${i}`, at: [p[0], p[1], p[2] - s.low] })), swivel: { at: [pivot[0], pivot[1], pivot[2] - s.low], angle: engines.gimbal_deg },
      sizes: [{ from: [0, side, -s.low], to: [0, side, shape.length_m - s.low], metres: shape.length_m, name: 'Length' }, { from: [0, -shape.radius_m, -s.low * 1.1], to: [0, shape.radius_m, -s.low * 1.1], metres: 2 * shape.radius_m, name: 'Width' }],
    }
  }
  if (s.kind === 'model') {
    const { positions_m: rcs } = lander.rcs as { positions_m: [number, number][] }
    const { pad_offset_m: pad, pad_radius_m: radius } = lander.legs
    const side = pad + radius * 2
    return {
      // Across is recorded. How high each nozzle is comes from the model.
      thrust: [...rcs.map(([x, y], i) => ({ part: `rcs/${i}`, at: [x, y, 0.44 - s.soles] as P })), { part: 'main', at: [0, 0, 0.17 - s.soles] }],
      centre: [0, 0, 0],
      contact: [[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([x, y]) => ({ at: [x! * pad, y! * pad, -s.soles], radius, facing: 'z' })),
      sizes: [{ from: [side, side, -s.soles], to: [side, side, 0], metres: s.soles, name: 'Centre Of Mass Height' }, { from: [-pad, -side, -s.soles], to: [pad, -side, -s.soles], metres: 2 * pad, name: 'Pad To Pad' }],
    }
  }
  if (s.kind === 'port') {
    const side = s.radius * 1.25
    return {
      thrust: [], centre: [0, 0, 0],
      contact: [{ at: [s.port, 0, 0], radius: r.scenario.mechanism.ring_radius_m, facing: 'x' }],
      sizes: [
        { from: [-s.half, -side, -side], to: [s.half, -side, -side], metres: 2 * s.half, name: 'Length' }, { from: [-s.half * Math.sign(s.port), -side, -s.radius], to: [-s.half * Math.sign(s.port), -side, s.radius], metres: 2 * s.radius, name: 'Width' },
        { from: [0, 0, s.radius * 1.15], to: [s.port, 0, s.radius * 1.15], metres: Math.abs(s.port), name: 'Centre Of Mass To Port' },
      ],
    }
  }
  return { thrust: [], contact: [], sizes: [] }
}
