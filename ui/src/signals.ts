/** Turns recorded telemetry into plots. This file is the only place that knows signal names; a signal it
 *  has never seen is still offered, under its recorded name. */
import { titled } from './format'
import type { Rows, RunRecord, Telemetry } from './record'
import { axes, naming } from './units'

type Limit = { label: string; value: number }
export type Signal = {
  key: string
  label: string
  unit: string
  parts: string[]
  /** Where its parts begin among those of the whole signal, if it is a row of one. */
  from?: number
  /** One array per part. */
  values: number[][]
  /** Drawn as a wide band behind: the plan, or the command. */
  under?: number[][]
  underLabel?: string
  /** A plan recorded at its own times, drawn as dots there and nowhere between. */
  planned?: { time: number[]; values: number[][] }
  /** Each value holds until the next row, and the last row is only an end marker. */
  held?: boolean
  /** Worked out here from recorded values, not recorded. Always shown as such. */
  derived?: string
  /** What the name alone does not say. */
  note?: string
  limits?: Limit[]
  /** The craft it belongs to, where there are two. */
  of?: string
  /** Bookkeeping, not part of the state of a craft. */
  aside?: boolean
  shown: boolean
}

type Known = Pick<Signal, 'underLabel' | 'held' | 'note' | 'aside'> & { /** Shown as this many times the recorded number, in `unit`. */ times?: number; label: string; unit?: string; under?: string; parts?: string[]; limits?: (r: RunRecord) => Limit[] }
const BODY = axes('')
const [MAX, MIN] = ['Max', 'Min'].map((label) => (value?: number | null): Limit[] => (value == null ? [] : [{ label, value }])) as [(v?: number | null) => Limit[], (v?: number | null) => Limit[]]
const ARMS = ['Capture 1 Shoulder', 'Capture 1 Elbow', 'Capture 1 Finger', 'Capture 2 Shoulder', 'Capture 2 Elbow', 'Capture 2 Finger', 'Blocker 1', 'Blocker 2']
const ENGINES = ['FL Out', 'FL In', 'FR Out', 'FR In', 'RL Out', 'RL In', 'RR Out', 'RR In']
const BRIDLES = ['Front', 'Left', 'Right']
/** What a record of two craft that only names one of them says of the other. */
const STAGE = /^(position_m|velocity_m_s|quaternion|omega_rad_s|mass_kg)$/
const thrustLimits = (r: RunRecord) => [...MIN(engine(r)?.min_thrust_n), ...MAX(engine(r)?.max_thrust_n)]
export const engine = (r: RunRecord) => (r.vehicle ?? r.scenario.lander)?.engine as { min_thrust_n: number; max_thrust_n: number; max_gimbal_deg?: number } | undefined

const KNOWN: Record<string, Known> = {
  position_m: { label: 'Position', under: 'reference_position_m', underLabel: 'plan' },
  velocity_m_s: { label: 'Velocity', under: 'reference_velocity_m_s', underLabel: 'plan' },
  quaternion: { label: 'Attitude', parts: ['w', 'x', 'y', 'z'], note: 'A quaternion from body axes to world axes, scalar first' },
  omega_rad_s: { label: 'Turn Rates', parts: BODY, note: 'About the body axes' },
  applied_force_n: { label: 'Force', under: 'commanded_force_n', underLabel: 'command', held: true },
  mass_kg: { label: 'Mass' },
  saturated: { label: 'Thrust Saturated', unit: 'yes = 1', held: true },
  contact_force_n: { label: 'Contact Force' },
  torque_n_m: { label: 'Torque', parts: BODY, held: true, note: 'About the body axes' },
  plan_start_s: { label: 'Plan Start', held: true, aside: true, note: 'When the plan being flown began. It steps when guidance changes its plan' },
  energy_j: { label: 'Energy', aside: true },
  'touchdown.stroke_m': { label: 'Leg Stroke', parts: ['Leg 1', 'Leg 2', 'Leg 3', 'Leg 4'], limits: (r) => MAX(r.scenario.lander?.legs?.travel_m) },
  'touchdown.thrust_n': { label: 'Thrust', note: "Along the body's axis", limits: (r) => MAX(r.scenario.lander?.max_thrust_n) },
  'attitude_landing.thrust_n': { label: 'Thrust Vector', parts: BODY, held: true, note: 'Along the body axes' },
  'docking.contact_force_n': { label: 'Contact Force', note: "The whole force between the craft, contact and latch together, on the chaser's ring" },
  'docking.stroke_m': { label: 'Ring Stroke', limits: (r) => MAX(r.scenario.mechanism?.travel_m) },
  'docking.force_n': { label: 'Thruster Force', parts: BODY, held: true, note: "Along the chaser's body axes" },
  'docking.torque_n_m': { label: 'Thruster Torque', parts: BODY, held: true, note: "About the chaser's body axes" },
  altitude_m: { label: 'Altitude', note: 'Of the soles, above the height of the landing site' },
  'lunar_landing.thrust_n': { label: 'Thrust', note: "Average since the row before, along the body's axis", limits: (r) => { const l = r.scenario.lander; return MAX(l && l.main.thrust_n + l.rcs.thrust_n * l.rcs.positions_m.length) } },
  // No limit line: the travel is so much more than the crush that the plot would look empty.
  'lunar_landing.stroke_m': { label: 'Leg Crush', unit: 'mm', times: 1000, parts: ['NE', 'NW', 'SW', 'SE'], note: 'Recorded in metres' },
  'orbital_docking.contact_force_n': { label: 'Ring Load', note: "On the ring from the target, along ICRF's axes" },
  'orbital_docking.stroke_m': { label: 'Ring Stroke', limits: (r) => MAX(r.scenario.mechanism?.travel_m) },
  'orbital_refuelling.stroke_m': { label: 'Probe Stroke', limits: (r) => MAX(r.scenario.mechanism?.travel_m) },
  'orbital_refuelling.propellant_used_kg': { label: 'Propellant Burnt', parts: ['Chaser', 'Target'], note: 'By the thrusters, from the same tanks' },
  propellant_kg: { label: 'Propellant', parts: ['Oxygen', 'Methane'], note: 'In its tanks' },
  liquid_m: { label: 'Liquid Height', parts: ['Oxygen', 'Methane'], note: 'Of the middle of the liquid, over the bottom of the skirt', aside: true },
  flow_kg_s: { label: 'Flow', parts: ['Oxygen', 'Methane'], note: 'From the chaser to the target' },
  joint_force_n: { label: 'Force Between Ships', parts: BODY, note: "On the chaser, along its body axes. Average since the row before" },
  balance_m: { label: 'Centre Of Mass', parts: BODY, note: "Of both ships and all their propellant, along the chaser's body axes" },
  pair_error_deg: { label: 'Pair Attitude Error', note: 'How far the joined craft are turned from where they should point. Before the hooks close there is no pair, and it is 0', limits: (r) => MAX(r.scenario.gates?.pair_attitude_deg) },
  hook_force_n: { label: 'Hook Load', parts: BODY, note: "On the chaser through the closed hooks, along the target's body axes. Average since the row before" },
  hook_moment_n_m: { label: 'Hook Moment', parts: BODY, note: "On the chaser through the closed hooks, about the port, along the target's body axes. Average since the row before" },
  attitude_error_deg: { label: 'Attitude Error', note: 'How far the target is turned from where it should point', limits: (r) => MAX(r.scenario.gates?.attitude_deg) },
  probes_m: { label: 'Probe Position', parts: BODY, aside: true, note: "Of the middle of the four tips, along the chaser's body axes" },
  probes_tilt_deg: { label: 'Probe Tilt', parts: BODY, aside: true, note: "About the chaser's body axes" },
  locked: { label: 'Locked', unit: 'yes = 1' },
  thruster_share: { label: 'Thrusters Firing', unit: 'share', note: 'Share of the time since the row before that each thruster was on' },
  rcs_share: { label: 'RCS Firing', unit: 'share', parts: ['E1', 'E2', 'N1', 'N2', 'W1', 'W2', 'S1', 'S2'], note: 'Share of the time since the row before that each engine was on' },
  main_share: { label: 'Main Engine Firing', unit: 'share', note: 'Share of the time since the row before that it was on' },
  foot_contact: { label: 'Foot Sensors', unit: 'touching = 1', parts: ['NE', 'NW', 'SW', 'SE'] },
  above_arms_m: { label: 'Height Above Arms', note: 'Of the pins, over the tops of the pads' },
  pins_m: { label: 'Pins From The Catch', parts: ['+y Along', '+y Across', '+y Up', '−y Along', '−y Across', '−y Up'], note: "Of each pin's pad, from the middle of the catch: the way the arms point, to their left, and up", aside: true },
  pitch_deg: { label: 'Pitch', note: 'Of the nose above the horizon, and past 90° once it leans back over' },
  angle_of_attack_deg: { label: 'Angle Of Attack', note: 'Between the nose and the way it moves through the air' },
  'tower_catch.throttle': { label: 'Throttle', unit: 'share', parts: ['Engine 1', 'Engine 2', 'Engine 3'], limits: (r) => MIN(r.scenario.ship?.engines?.least_throttle) },
  gimbal_deg: { label: 'Engine Swivel', parts: ['1 About x', '1 About y', '2 About x', '2 About y', '3 About x', '3 About y'], note: 'Each engine about the body axes, x and then y' },
  'tower_catch.thrust_n': { label: 'Thrust', note: 'Of all the engines together' },
  roll_torque_n_m: { label: 'Roll Torque', note: 'From cold gas, about the body axis' },
  flap_deg: { label: 'Flap Fold', parts: ['Fore +y', 'Fore −y', 'Aft +y', 'Aft −y'], note: 'From straight out, away from the belly', limits: (r) => MAX(r.scenario.ship?.shape?.aft?.folded_deg) },
  air_force_n: { label: 'Air Force', parts: BODY, note: 'Along the body axes' },
  air_torque_n_m: { label: 'Air Torque', parts: BODY, note: 'About the body axes' },
  arm_travel_m: { label: 'Arm Travel', parts: ['+y', '−y'], note: "How far each arm's pad is pushed down", limits: (r) => MAX(r.scenario.tower?.travel_m) },
  pin_contact: { label: 'Pins On The Arms', unit: 'touching = 1', parts: ['+y', '−y'] },
  arm_force_n: { label: 'Load On The Arms', note: 'From the ship, both arms together' },
  phase: { label: 'Phase', unit: 'number', note: 'Counted from 0 in the order flown', aside: true },
  map_m: { label: 'Ground Track', parts: ['East', 'North'], note: 'Along the curved surface, from the landing site', aside: true },
  target_m: { label: 'Aim Point', parts: ['East', 'North'], note: 'Where guidance was heading, along the surface' },
  yaw_torque_n_m: { label: 'Yaw Torque', held: true, note: 'From cold gas, about the body axis' },
  pad_tilt_deg: { label: 'Pad Tilt', note: "Each pad on its ball joint, about the body's x and then y", aside: true },
  range_m: { label: 'Range', note: 'Between the docking planes' },
  lateral_m: { label: 'Lateral Offset', limits: (r) => MAX(r.scenario.capture_limits?.lateral_m) },
  closing_m_s: { label: 'Closing Speed', limits: (r) => { const [lo, hi] = r.scenario.capture_limits?.closing_m_s ?? []; return [...MIN(lo), ...MAX(hi)] } },
  misaligned_deg: { label: 'Misalignment', note: 'Between the docking planes, turned any way' },
  ring_m: { label: 'Ring Position', parts: BODY, aside: true, note: "Along the chaser's body axes, from its centre of mass" },
  ring_tilt_deg: { label: 'Ring Tilt', parts: BODY, aside: true, note: "About the chaser's body axes" },
  target_torque_n_m: { label: 'Target Torque', parts: BODY, held: true, note: 'What the target turns itself with to hold its attitude' },
  propellant_used_kg: { label: 'Propellant Used' },
  gap_m: { label: 'Gap', note: "From the servicer's deck to the near face of the target" },
  'orbital_capture.lateral_m': { label: 'Lateral Offset', note: "Of the middle of the target, from the line straight out of the servicer's deck" },
  'orbital_capture.closing_m_s': { label: 'Closing Speed' },
  lateral_m_s: { label: 'Lateral Speed', note: "Of the middle of the target, across the line straight out of the servicer's deck, as seen from there" },
  'orbital_capture.misaligned_deg': { label: 'Misalignment', note: 'Between the servicer and the target as it should meet it, turned any way' },
  mismatch_deg_s: { label: 'Turning Mismatch', note: 'Between the turn rates of the two craft' },
  turning_deg_s: { label: 'Turn Rate', note: 'Of the servicer, against axes that go round with the orbit. Once it holds the target, of both' },
  arm_deg: { label: 'Arm Joints', parts: ARMS, note: 'Of each joint from straight on, outwards', aside: true },
  arm_load_n: { label: 'Arm Load', parts: ['Capture 1', 'Capture 2', 'Blocker 1', 'Blocker 2'], note: 'The size of the push of each arm on the target. Average since the row before', limits: (r) => MAX(r.scenario.gates?.peak_load_n) },
  deck_load_n: { label: 'Deck Load', note: "The size of the push of the servicer's deck on the target. Average since the row before" },
  grip_force_n: { label: 'Grip Force', parts: BODY, note: "The whole force on the target from the servicer, along the target's body axes. Average since the row before" },
  caged: { label: 'Caged', unit: 'yes = 1' },
  held: { label: 'Held', unit: 'yes = 1' },
  hooked: { label: 'Hooks Closed', unit: 'yes = 1' },
  latched: { label: 'Latched', unit: 'yes = 1' },
  order_n: { label: 'Thrust Orders', parts: ENGINES, held: true, note: 'To each engine, front or rear and left or right. Of each pair, the outer one leans out' },
  'sky_crane.thrust_n': { label: 'Engine Thrust', parts: ENGINES, note: 'Of each engine, front or rear and left or right. It follows its order at a limited rate', limits: (r) => MAX(r.scenario.stage?.engines?.most_n) },
  effective_mass_kg: { label: 'Mass Held Up', note: 'The upward thrust asked for, over gravity. The rover is taken to be down once its average falls below the line', limits: (r) => { const v = r.scenario.flight?.watch?.mean_kg; return v ? [{ label: 'Down Below', value: v }] : [] } },
  lean_deg: { label: 'Lean', note: "Of the stage's axis from vertical", limits: (r) => MAX(r.scenario.flight?.max_lean_deg) },
  'sky_crane.attitude_error_deg': { label: 'Attitude Error', note: 'How far the stage is turned from where it should point' },
  rover_tilt_deg: { label: 'Tilt', note: 'Of the rover from vertical', limits: (r) => [{ label: 'Max At Rest', value: r.scenario.gates?.tilt_deg }].filter((l) => l.value != null) },
  swing_deg: { label: 'Swing', note: 'Of the rover under the stage, from straight down. It is 0 until the rover is let go', limits: (r) => MAX(r.scenario.gates?.swing_deg) },
  leg_deg: { label: 'Leg Joints', parts: ['Left Rocker', 'Left Front', 'Left Rear', 'Left Bogie', 'Right Rocker', 'Right Front', 'Right Rear', 'Right Bogie'], note: 'Of each part from where it was folded. Lowering the front counts as positive', aside: true },
  wheels_down: { label: 'Wheels On The Ground', unit: 'touching = 1', parts: ['L Front', 'L Mid', 'L Rear', 'R Front', 'R Mid', 'R Rear'], note: 'On the left and on the right' },
  bridle_out_m: { label: 'Bridle Paid Out', parts: BRIDLES },
  bridle_pull_n: { label: 'Bridle Pull', parts: BRIDLES, note: 'A bridle can pull and cannot push' },
  bridles_cut: { label: 'Bridles Cut', unit: 'yes = 1' },
  momentum_n_s: { label: 'Momentum', aside: true },
  angular_momentum_n_m_s: { label: 'Angular Momentum', aside: true },
  delta_v_m_s: { label: 'Burns' },
  chaser_icrf_m: { label: 'Chaser Position, ICRF', parts: BODY, aside: true },
  target_icrf_m: { label: 'Target Position, ICRF', parts: BODY, aside: true },
  minus_linear_m: { label: 'Error Of Linear Plan', aside: true, note: "How far the flight departs from the plan's linear equations" },
  minus_second_order_m: { label: 'Error With Next Order', aside: true, note: 'The same, once the next order of gravity is added to them' },
}
const UNDER = new Set(Object.values(KNOWN).map((k) => k.under))
/** Shown until someone chooses otherwise. For a problem not listed, everything recorded is. */
const FIRST: Record<string, string[]> = {
  landing: ['position_m', 'velocity_m_s', 'applied_force_n', 'thrust', 'propellant'],
  touchdown: ['position_m', 'velocity_m_s', 'tilt', 'stroke_m', 'contact_force_n', 'thrust_n'],
  attitude_landing: ['position_m', 'velocity_m_s', 'thrust', 'tilt', 'turn_rate', 'gimbal'],
  lunar_landing: ['altitude_m', 'velocity_m_s', 'thrust_n', 'rcs_share', 'tilt', 'stroke_m'],
  docking: ['range_m', 'closing_m_s', 'lateral_m', 'stroke_m', 'force_n'],
  orbital_docking: ['range_m', 'closing_m_s', 'lateral_m', 'misaligned_deg', 'thruster_share', 'stroke_m'],
  /** Where the two then fly as one. */
  'orbital_docking.pair': ['range_m', 'closing_m_s', 'lateral_m', 'thruster_share', 'target_thruster_share', 'pair_error_deg'],
  orbital_refuelling: ['range_m', 'closing_m_s', 'chaser_propellant_kg', 'target_propellant_kg', 'flow_kg_s', 'attitude_error_deg'],
  orbital_capture: ['gap_m', 'turning_deg_s', 'lateral_m', 'arm_deg', 'arm_load_n', 'thruster_share'],
  tower_catch: ['above_arms_m', 'velocity_m_s', 'pitch_deg', 'throttle', 'flap_deg', 'arm_travel_m'],
  sky_crane: ['rover_position_m', 'velocity_m_s', 'lean_deg', 'thrust_n', 'effective_mass_kg', 'bridle_pull_n'],
  rendezvous: ['position_m', 'velocity_m_s', 'delta_v_m_s', 'minus_linear_m'],
}

/** Two craft share a table: chaser_position_m is the Position of the Chaser. */
function lookUp(problem: string, key: string): { known?: Known; of?: string } {
  const [, of, rest] = /^(chaser|target|rover)_(.+)$/.exec(key) ?? (problem === 'sky_crane' && STAGE.test(key) ? ['', 'stage', key] : [])
  const known = KNOWN[`${problem}.${key}`] ?? (of === 'stage' ? undefined : KNOWN[key])
  // A signal known by its whole name belongs to both craft, unless it says otherwise.
  if (known) return of === 'rover' ? { known: { ...known, label: `Rover ${known.label}` }, of } : key === 'target_torque_n_m' ? { known, of } : { known }
  const own = rest && KNOWN[rest]
  return own ? { known: { ...own, label: `${titled(of!)} ${own.label}` }, of } : {}
}

const columns = (rows: Rows): number[][] => {
  const first = rows[0]
  if (!Array.isArray(first)) return [(rows as (number | boolean)[]).map(Number)]
  return first.map((_, i) => (rows as number[][]).map((r) => r[i]!))
}
const size = (cols: number[][]) => cols[0]!.map((_, i) => Math.hypot(...cols.map((c) => c[i]!)))
const degrees = (rad: number) => (rad * 180) / Math.PI
const lean = (up: number) => degrees(Math.acos(Math.min(1, Math.max(-1, up))))
const partNames = (n: number, frame: string) => (n === 1 ? ['Value'] : n === 3 ? axes(frame) : Array.from({ length: n }, (_, i) => String(i + 1)))

/** Simple display values. Each works on the flight and on a plan that recorded the same things. */
const DERIVED: { key: string; label: string; unit: string; from: string; part?: string; held?: boolean; only?: (r: RunRecord) => boolean; why: string; of: (cols: number[][], r: RunRecord) => number[]; limits?: (r: RunRecord) => Limit[] }[] = [
  { key: 'thrust', label: 'Thrust', unit: 'N', from: 'applied_force_n', held: true, why: 'Size of the recorded force', of: size, limits: thrustLimits },
  { key: 'thrust', label: 'Thrust', unit: 'N', from: 'thrust_n', held: true, only: (r) => r.problem === 'attitude_landing', why: 'Size of the recorded thrust', of: size, limits: thrustLimits },
  { key: 'throttle', label: 'Throttle', unit: '%', from: 'applied_force_n', held: true, only: (r) => !!engine(r), why: "Recorded force as a share of the engine's maximum", of: (c, r) => size(c).map((f) => (100 * f) / engine(r)!.max_thrust_n) },
  { key: 'tilt', label: 'Tilt', unit: '°', from: 'applied_force_n', held: true, only: (r) => !r.telemetry.quaternion, why: 'Angle between the recorded force and vertical. The run records no attitude', of: (_, r) => pointing(r).map((p) => lean(p[2])) },
  // The third part of the body's z axis in world axes, from its quaternion.
  { key: 'tilt', label: 'Tilt', unit: '°', from: 'quaternion', only: (r) => r.frame.endsWith('_enu') && !r.telemetry.lean_deg, why: "Angle between the recorded body axis and vertical", of: ([, x, y]) => x!.map((v, i) => lean(1 - 2 * (v * v + y![i]! ** 2))),
    limits: (r) => [...MAX(r.scenario.limits?.max_tilt_deg), ...(r.scenario.gates?.rest_tilt_deg ? [{ label: 'Max At Rest', value: r.scenario.gates.rest_tilt_deg }] : [])] },
  { key: 'turn_rate', label: 'Turn Rate', unit: '°/s', from: 'omega_rad_s', why: 'Size of the recorded turn rates', of: (c) => size(c).map(degrees), limits: (r) => MAX(r.scenario.limits?.max_rate_deg_s) },
  { key: 'gimbal', label: 'Gimbal', unit: '°', from: 'thrust_n', held: true, only: (r) => r.problem === 'attitude_landing', why: "Angle between the recorded thrust and the body's axis", of: ([x, y, z]) => x!.map((v, i) => degrees(Math.atan2(Math.hypot(v, y![i]!), z![i]!))), limits: (r) => MAX(engine(r)?.max_gimbal_deg) },
  { key: 'propellant', label: 'Propellant Used', unit: 'kg', from: 'mass_kg', part: 'Used', why: 'Starting mass minus recorded mass', of: ([m]) => m!.map((v) => m![0]! - v) },
  { key: 'speed', label: 'Speed', unit: 'm/s', from: 'velocity_m_s', why: 'Size of the recorded velocity', of: size },
]

export function signals(r: RunRecord): Signal[] {
  if (!r.time.length) return []
  const first = (r.telemetry.pair_error_deg && FIRST[`${r.problem}.pair`]) || FIRST[r.problem]
  const shown = (key: string, known: boolean) => !known || !first || first.includes(key)
  const plan = (key: string, of: (rows: Rows) => number[][]) => { const rows = r.plan?.telemetry[key]; return r.plan && rows?.length ? { time: r.plan.time, values: of(rows) } : undefined }
  const out: Signal[] = []
  for (const [key, rows] of Object.entries(r.telemetry)) {
    if (UNDER.has(key)) continue
    const { known, of } = lookUp(r.problem, key)
    const values = columns(rows).map((c) => (known?.times ? c.map((v) => v * known.times!) : c))
    const under = known?.under && r.telemetry[known.under]
    const limits = known?.limits?.(r)
    out.push({
      key, values, of, label: known?.label ?? key, unit: known ? (known.unit ?? naming(key).unit) : '',
      parts: known?.parts?.length === values.length ? known.parts : partNames(values.length, r.frame),
      under: under ? columns(under) : undefined, underLabel: known?.underLabel, held: known?.held, note: known?.note, aside: known?.aside,
      planned: plan(key, columns), limits: limits?.length ? limits : undefined, shown: shown(key, !!known),
    })
  }
  for (const d of DERIVED) {
    const source = out.find((s) => s.key === d.from)
    if (!source || (d.only && !d.only(r))) continue
    const of = (cols: number[][]) => [d.of(cols, r)]
    const limits = d.limits?.(r)
    out.push({
      key: d.key, of: source.of, label: source.of ? `${titled(source.of)} ${d.label}` : d.label, unit: d.unit, parts: [d.part ?? 'Size'], values: of(source.values), held: d.held, derived: d.why, limits: limits?.length ? limits : undefined, shown: !!first?.includes(d.key),
      under: source.under && (d.key === 'thrust' || d.key === 'speed') ? of(source.under) : undefined, underLabel: source.underLabel,
      planned: plan(d.from, (rows) => of(columns(rows))),
    })
  }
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

/** What a craft's own state is made of. */
export const stateOf = (all: Signal[], craft?: string) => all.filter((s) => !s.aside && (!s.of || s.of === craft))
export const vectors = (t: Telemetry, key: string) => { const rows = t[key]; return Array.isArray(rows?.[0]) && rows[0].length === 3 ? (rows as number[][]) : undefined }

/** A signal with many parts, such as twelve thrusters, takes several rows. In one the card ran past the panel. */
export const split = (s: Signal): Signal[] => {
  const n = s.parts.length
  if (n <= 4) return [s]
  // As even as can be: a row of one would have no heading to say which part it is.
  const rows = Math.ceil(n / 4)
  return Array.from({ length: rows }, (_, i) => {
    const some = [Math.floor((i * n) / rows), Math.floor(((i + 1) * n) / rows)] as const
    return { ...s, key: `${s.key} ${i}`, from: some[0], parts: s.parts.slice(...some), values: s.values.slice(...some) }
  })
}

/** The value at a row, or none where a held signal has ended. */
export const valueAt = (s: Signal, part: number, k: number): number | undefined =>
  s.held && k === s.values[part]!.length - 1 ? undefined : s.values[part]![k]

export const partColor = (s: Signal, part: number) => (s.parts.length === 1 ? 'scalar' : `axis-${(((s.from ?? 0) + part) % 4) + 1}`)
