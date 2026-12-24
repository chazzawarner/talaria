/** Moments worth jumping to. Each comes from the record; the record itself has no event list yet. */
import { titled } from './format'
import { endTime, type RunRecord } from './record'
import { signals } from './signals'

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
  const speed = signals(r).find((s) => s.key === 'speed')?.values[0]
  if (speed) out.push(at(speed.indexOf(Math.max(...speed)), { label: 'Top Speed', detail: 'Calculated: the row with the largest recorded velocity' }))
  const saturated = r.telemetry.saturated?.findIndex(Boolean) ?? -1
  if (saturated >= 0) out.push(at(saturated, { label: 'Thrust Saturated', detail: 'The first row recorded as saturated' }))
  if (r.time[n - 1]! < endTime(r) * 0.99) out.push({ label: 'Plan Ends', time: r.guidance.final_time_s, detail: 'The planned end, which this flight did not reach' })
  return out
}
