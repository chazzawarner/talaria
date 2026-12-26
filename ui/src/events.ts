/** Moments worth jumping to. Each comes from the record; the record itself has no event list yet. */
import { titled } from './format'
import { endTime, type RunRecord } from './record'
import { signals, vectors } from './signals'
import { landingSites } from './sites'

export type TimelineEvent = {
  label: string
  time: number
  /** The row to jump to, or none for a time the flight never reached. */
  row?: number
  detail: string
  failed?: boolean
}

export function events(r: RunRecord): TimelineEvent[] {
  const n = r.time.length
  if (!n) return []
  const at = (row: number, e: Omit<TimelineEvent, 'time' | 'row'>): TimelineEvent => ({ ...e, row, time: r.time[row]! })
  const out = [at(n - 1, { label: titled(r.verdict.reason), detail: 'How the flight ended', failed: !r.verdict.passed })]
  const touch = r.results.contact_time_s
  const touched = touch === undefined ? -1 : r.time.findIndex((t) => t >= touch)
  if (touched >= 0) out.push(at(touched, { label: 'First Contact', detail: 'The first row at or after the recorded time of contact' }))
  // A run flown in phases records when each began.
  for (const [key, time] of Object.entries(r.results)) {
    const phase = /^(.+)_starts_s$/.exec(key)?.[1]
    const row = phase ? r.time.findIndex((t) => t >= time - 1e-6) : -1
    if (row > 0) out.push(at(row, { label: titled(phase!), detail: 'The first row of a recorded phase of the flight' }))
  }
  const latched = r.telemetry.latched?.findIndex(Boolean) ?? -1
  if (latched >= 0) out.push(at(latched, { label: 'Latched', detail: 'The first row recorded as latched' }))
  const hooked = r.telemetry.hooked?.findIndex(Boolean) ?? -1
  if (hooked >= 0) out.push(at(hooked, { label: 'Hooks Closed', detail: 'The first row recorded with the hooks closed' }))
  const locked = r.telemetry.locked?.findIndex(Boolean) ?? -1
  if (locked >= 0) out.push(at(locked, { label: 'Locked', detail: 'The first row recorded with the ships locked together' }))
  const grounded = r.telemetry.wheels_down?.findIndex((v) => (v as number[]).some(Boolean)) ?? -1
  if (grounded >= 0) out.push(at(grounded, { label: 'First Contact', detail: 'The first row recorded with a wheel on the ground' }))
  const cut = r.telemetry.bridles_cut?.findIndex(Boolean) ?? -1
  if (cut >= 0) out.push(at(cut, { label: 'Bridles Cut', detail: 'The first row recorded with the bridles cut' }))
  // Arms that close round something: a cage round it, the first touch of it, and what they hold at rest.
  for (const [key, label, detail] of [['caged_s', 'Caged', 'The first row at or after the arms had closed the way out'], ['touched_s', 'First Contact', 'The first row at or after the arms first touched the target'], ['held_s', 'Held', 'The first row at or after the target was found at rest in the arms']] as const) {
    const time = r.results[key]
    const row = time === undefined ? -1 : r.time.findIndex((t) => t >= time - 1e-6)
    if (row >= 0) out.push(at(row, { label, detail }))
  }
  vectors(r.telemetry, 'delta_v_m_s')?.flatMap((v, row) => (v.some((x) => x !== 0) ? [row] : []))
    .forEach((row, i) => out.push(at(row, { label: `Burn ${i + 1}`, detail: 'A recorded change of velocity' })))
  if (r.plans) (r.telemetry.plan_start_s as number[] | undefined)?.forEach((s, row, all) => {
    const plan = r.plans!.findIndex((p) => Math.abs(p.start - s) < 1e-9)
    if (row > 0 && s !== all[row - 1] && plan > 0) out.push(at(row, { label: `Plan ${plan + 1}`, detail: 'Guidance changed its plan' }))
  })
  for (const s of landingSites(r).slice(1)) out.push(at(s.k, { label: 'New Landing Site', detail: `Guidance moved it ${s.moved.toFixed(0)} m` }))
  const speed = signals(r).find((s) => s.key === 'speed')?.values[0]
  if (speed) out.push(at(speed.reduce((best, v, i) => (v > speed[best]! ? i : best), 0), { label: 'Top Speed', detail: 'Calculated: the row with the largest recorded velocity' }))
  const saturated = r.telemetry.saturated?.findIndex(Boolean) ?? -1
  if (saturated >= 0) out.push(at(saturated, { label: 'Thrust Saturated', detail: 'The first row recorded as saturated' }))
  if (r.plannedEnd !== undefined && r.time[n - 1]! < endTime(r) * 0.99) out.push({ label: 'Plan Ends', time: r.plannedEnd, detail: 'The planned end, which this flight did not reach' })
  return out
}
