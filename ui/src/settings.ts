/** Turns the library's own schema and a scenario's values into form fields. No setting is listed
 *  here: a new problem's numbers appear by themselves. The tables below only improve the wording. */

import { axes, label, naming } from './units'

export type Vector = (number | null)[]
export type Value = number | null | Vector | { [key: string]: number | null | Vector }
/** Dotted path to value, as library.py applies them. */
export type Changes = Record<string, Value | string>

export type Schema = {
  $ref?: string; $defs?: Record<string, Schema>; title?: string; type?: string; anyOf?: Schema[]
  properties?: Record<string, Schema>; prefixItems?: Schema[]; items?: Schema; additionalProperties?: boolean | Schema
  minimum?: number; maximum?: number; exclusiveMinimum?: number; exclusiveMaximum?: number
}
type Tree = { [key: string]: unknown }
export type ScenarioFile = {
  /** Only landing keeps its vehicle in a second file. */
  files: { scenario: Tree & { name: string; frame: string; guidance?: { algorithm?: string } }; vehicle?: Tree & { id: string } }
  schema: { scenario: Schema; vehicle?: Schema }
  /** What can be chosen from. None where the problem gives no choice. */
  algorithms: string[]
}

export type Limits = { min?: number; max?: number; above?: number; below?: number; whole: boolean; optional: boolean }
type Plain = { key: string; label: string; unit: string } & ({ kind: 'number'; limits: Limits } | { kind: 'vector'; parts: string[]; limits: Limits[]; optional: boolean })
export type Option = { label: string; fields: Plain[] }
export type Setting = { path: string; group: string; was: Value } & (Plain | { kind: 'choice'; key: string; label: string; unit: string; options: Option[] })

const GROUPS: Record<string, string> = {
  initial: 'Start', final_time: 'Flight Time', vehicle: 'Vehicle', truth: 'Actual Conditions', constraints: 'Flight Limits',
  final: 'Finish', duration_orbits: 'Flight Time', limits: 'Flight Limits', lander: 'Lander', chaser: 'Chaser', target: 'Target', mechanism: 'Docking Ring', capture_limits: 'Capture Limits',
  ship: 'Ship', stage: 'Descent Stage', rover: 'Rover', bridles: 'Bridles', stack: 'Joined Flight', pair: 'Joined Flight', tower: 'Tower', air: 'Air', ground: 'Ground', orbit: 'Orbit', guidance: 'Guidance', navigation: 'Navigation Errors', final_descent: 'Final Descent', believed: 'Assumed Target', closing: 'Closing The Arms', stop: 'Joined Flight', control: 'Control', gates: 'Pass Limits',
}
const LABELS: Record<string, string> = { 'scenario.guidance.gravity_m_s2': 'Assumed Gravity', 'vehicle.engine.isp_s': 'Specific Impulse',
  'scenario.stack.rest_s': 'Time At Rest', 'scenario.pair.rest_s': 'Time At Rest', 'scenario.pair.after_s': 'Time Afterwards', 'scenario.pair.rate_deg_s': 'Turn Rate', 'scenario.pair.acceleration_deg_s2': 'Turn Acceleration', 'scenario.stack.settling_m_s2': 'Settling Push', 'scenario.stack.settle_s': 'Time To Settle', 'scenario.stack.moved_kg': 'Propellant To Move',
  'scenario.stack.ramp_s': 'Time To Open Or Close Valves', 'scenario.stack.after_s': 'Time Afterwards', 'scenario.chaser.afloat': 'Liquid Starts At, 0 Bottom To 1 Top', 'scenario.target.afloat': 'Liquid Starts At, 0 Bottom To 1 Top',
  'scenario.flight.hold_m': 'Hold Position', 'scenario.flight.hold_s': 'Hold Time', 'scenario.flight.final_m': 'Straight Way In From', 'scenario.flight.trigger_m': 'Arms Close From', 'scenario.flight.envelope_m': 'Arms Close Within, Sideways', 'scenario.flight.meeting.renew_s': 'Path Redrawn Every',
  'scenario.gates.lateral_m_s': 'Lateral Speed', 'scenario.gates.mismatch_deg_s': 'Turning Mismatch', 'scenario.stop.rest_s': 'Time At Rest', 'scenario.stop.steady_s': 'Time Afterwards', 'scenario.target.turned_deg': 'Turned At Start',
  'scenario.ground.stage_falls_at_m': 'Height Where The Stage Falls', 'scenario.rover.legs.pivot_m': 'Leg Pivot', 'scenario.rover.eyes_m': 'Bridle Eye', 'scenario.rover.legs.bogie_m': 'Bogie Hinge' }
/** Drawing hints, which nothing in a run reads, and measurements of a real flight, which are not settings. */
const HIDDEN = /\.visual$|^scenario\.reference$/

/** Parts of a craft or a flight whose settings would otherwise share a name. */
const PARTS: Record<string, string> = { forward: 'Fore Flap', aft: 'Aft Flap', engines: 'Engine', pins: 'Pin', fall: 'Fall', flip: 'Flip', capture: 'Capture', meeting: 'Meeting', oxygen: 'Oxygen Tank', methane: 'Methane Tank', warm_up: 'Warm Up', approach: 'Approach', pay_out: 'Pay Out', watch: 'Ground Watch', fly_away: 'Fly Away', alone: 'One Body', hanging: 'Two Bodies' }

const numeric = (s: Schema) => s.type === 'number' || s.type === 'integer'
const limits = (s: Schema, optional = false): Limits =>
  ({ min: s.minimum, max: s.maximum, above: s.exclusiveMinimum, below: s.exclusiveMaximum, whole: s.type === 'integer', optional })

export function settings({ files, schema }: ScenarioFile, algorithm: string): Setting[] {
  const out: Setting[] = []
  const frame = files.scenario.frame
  const [ENU, BODY] = [axes(frame), axes('')]
  const PAIRS: Record<string, string[]> = { lateral_m: BODY.slice(1), aim_error_m: BODY.slice(1), target_m: ENU.slice(0, 2), positions_m: BODY.slice(0, 2), strut_top_m: ['Out', 'Up'], tips_m: ['y', 'Up'], pivot_m: ['Ahead', 'Up'], bogie_m: ['Ahead', 'Up'], wheels_ahead_m: ['Front', 'Middle', 'Rear'], impulse: ['Thrust, N', 'Impulse, s'] }
  /** Only these run along the frame's axes. The rest turn about them, or belong to a body. Two numbers
   *  are a range. PAIRS names those that are neither. */
  const parts = (key: string, n: number, path: string) =>
    // A landing on a tower is planned the way its arms point.
    files.scenario.tower && path.includes('.phases.') ? ['Along The Arms', 'Across', 'Up'].slice(0, n) :
    PAIRS[key]?.length === n ? PAIRS[key] : n === 3 ? (/^(position|velocity|gravity|target|wind)_/.test(key) ? ENU : BODY) : n === 2 ? ['From', 'To'] : Array.from({ length: n }, (_, i) => String(i + 1))

  for (const root of ['scenario', 'vehicle'] as const) {
    const [from, top] = [files[root], schema[root]]
    if (!from || !top) continue
    const resolve = (s: Schema): Schema => (s.$ref ? top.$defs![s.$ref.split('/').pop()!]! : s)
    const plain = (key: string, s: Schema, path = ''): Plain | undefined => {
      const some = s.anyOf?.filter((o) => o.type !== 'null')
      if (numeric(s)) return { ...naming(key), kind: 'number', limits: limits(s) }
      if (some?.length === 1 && numeric(some[0]!)) return { ...naming(key), kind: 'number', limits: limits(some[0]!, true) }
      const vector = s.prefixItems ? s : some?.length === 1 ? some[0]! : undefined
      // One of its numbers may be left out by itself.
      const items = vector?.prefixItems?.map((i) => { const free = i.anyOf?.filter((o) => o.type !== 'null'); return free?.length === 1 ? { of: free[0]!, free: true } : { of: i, free: false } })
      if (items?.length && items.every((i) => numeric(i.of)))
        return { ...naming(key), kind: 'vector', parts: parts(key, items.length, path), limits: items.map((i) => limits(i.of, i.free)), optional: vector !== s }
    }
    /** `item` names the member of a list that these settings belong to, where it has no group of its own. */
    const walk = (value: Tree, s: Schema, path: string, group?: string, item = '') => {
      for (const [key, raw] of Object.entries(s.properties ?? {})) {
        const at = `${path}.${key}`
        if (HIDDEN.test(at)) continue
        const where = group ?? (key === 'mechanism' && files.scenario.stack ? 'Docking Probes' : GROUPS[key]) ?? label(key)
        const was = value[key] as Value
        const some = resolve(raw).anyOf?.map(resolve).filter((o) => o.type !== 'null')
        // A part a scenario may leave out, such as navigation errors, can be changed only where it is there.
        const part = some?.length === 1 && some[0]!.properties ? some[0]! : undefined
        if (part && !was) continue
        const here = part ?? resolve(raw)
        const one = plain(key, here, at)
        if (one) { out.push({ ...one, label: item + (LABELS[at] ?? one.label), path: at, group: where, was }); continue }
        const kinds = here.anyOf?.map(resolve)
        if (kinds?.every((o) => o.properties)) {
          const options = kinds.map((o) => ({ label: label(o.title ?? ''), fields: Object.entries(o.properties!).flatMap(([k, f]) => plain(k, resolve(f)) ?? []) }))
          out.push({ ...naming(key), kind: 'choice', options, path: at, group: where, was })
        } else if (here.properties) walk(was as Tree, here, at, where, PARTS[key] ? `${PARTS[key]} ` : item)
        else if (here.type === 'array' && (here.items || here.prefixItems)) {
          for (const [i, v] of (was as unknown as unknown[]).entries()) {
            const member = resolve(here.items ?? here.prefixItems![i]!)
            const nth = `${key === 'layout' && item === 'Engine ' ? item : `${item}${(LABELS[at] ?? naming(key).label).replace(/s$/, '')} `}${i + 1}`
            const vector = plain(key, member)
            // Those with names of their own, such as the phases of a flight, are groups.
            if (vector) out.push({ ...vector, label: nth, path: `${at}.${i}`, group: where, was: v as Value })
            else if (member.properties?.name) walk(v as Tree, member, `${at}.${i}`, label((v as Tree).name as string) + (key === 'arms' ? ' Arms' : ''))
            else if (member.properties) walk(v as Tree, member, `${at}.${i}`, where, `${nth} `)
          }
        }
        else if (here.additionalProperties === true) {
          // Options the schema leaves to the algorithm. Another algorithm starts from its own.
          if (algorithm !== files.scenario.guidance?.algorithm) continue
          for (const [k, v] of Object.entries(was as Tree))
            if (typeof v === 'number') out.push({ ...naming(k), kind: 'number', limits: { whole: Number.isInteger(v), optional: false }, path: `${at}.${k}`, group: where, was: v })
        }
      }
    }
    walk(from, top, root, root === 'vehicle' ? GROUPS['vehicle'] : undefined)
  }
  const order = Object.values(GROUPS).flatMap((g) => (g === GROUPS.mechanism ? [g, 'Docking Probes'] : [g]))
  const rank = (s: Setting) => (order.indexOf(s.group) + 1) || order.length + 1
  return out.sort((a, b) => rank(a) - rank(b))
}

export const blank = (o: Option): Value => Object.fromEntries(o.fields.map((f) => [f.key, f.kind === 'number' ? null : f.parts.map(() => null)]))
export const chosen = (options: Option[], value: Value) => options.findIndex((o) => o.fields.every((f) => f.key in (value as object)))
export const same = (a: Value, b: Value) => JSON.stringify(a) === JSON.stringify(b)

export function problem(v: number | null, l: Limits): string {
  if (v === null) return l.optional ? '' : 'enter a number'
  if (l.whole && !Number.isInteger(v)) return 'must be a whole number'
  if (l.above !== undefined && v <= l.above) return `must be above ${l.above}`
  if (l.below !== undefined && v >= l.below) return `must be below ${l.below}`
  if (l.min !== undefined && v < l.min) return `must be at least ${l.min}`
  if (l.max !== undefined && v > l.max) return `must be at most ${l.max}`
  return ''
}

/** One box of a vector. One that may be left out is left out whole. */
export const partProblem = (value: Vector | null, i: number, f: { limits: Limits[]; optional: boolean }) =>
  f.optional && !value?.some((v) => v !== null) ? '' : problem(value?.[i] ?? null, f.limits[i]!)

export function written(v: Value, unit = ''): string {
  if (v === null) return 'none'
  if (Array.isArray(v)) return `(${v.join(', ')})${unit && ` ${unit}`}`
  if (typeof v === 'object') return Object.entries(v).map(([k, x]) => { const n = naming(k); return `${n.label.toLowerCase()} ${written(x, n.unit)}` }).join(', ')
  return `${v}${unit === '°' ? unit : unit && ` ${unit}`}`
}

/** What to send for a run. An edited run gets its own name and says what was changed, so its record
 *  can never be read as the original scenario. */
export function changes(file: ScenarioFile, all: Setting[], edits: Record<string, Value>, name?: string): { name: string; edited: Setting[]; send: Changes } {
  const { scenario, vehicle } = file.files
  const edited = all.filter((s) => s.path in edits && !same(edits[s.path]!, s.was))
  const send: Changes = Object.fromEntries(edited.map((s) => [s.path, edits[s.path]!]))
  const called = name ?? (edited.length ? `${scenario.name}_edited` : scenario.name)
  if (called !== scenario.name) send['scenario.name'] = called
  if (edited.length)
    send['scenario.description'] = `Edited from ${scenario.name}. ${edited.map((s) => `${s.group}${s.kind === 'choice' ? '' : `, ${s.label}`}: ${written(edits[s.path]!, s.unit)} (was ${written(s.was, s.unit)})`).join('. ')}.`
  if (vehicle && edited.some((s) => s.path.startsWith('vehicle.'))) send['vehicle.id'] = `${vehicle.id}_edited`
  return { name: called, edited, send }
}
