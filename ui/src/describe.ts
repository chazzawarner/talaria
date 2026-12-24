/** What the library says a run's problem and craft are. It is asked once for each record. */
import { useEffect, useState } from 'react'
import { api } from './api'
import type { RunRecord } from './record'
import { naming } from './units'

type Value = number | string | boolean | (number | number[])[]
export type Row = { path: string; value: Value; source: string | null }
export type Description = {
  goal: string
  equations: { name: string; latex: string }[]
  symbols: (Row & { latex: string; meaning: string })[]
  evidence: string[]
  craft: { name: string; values: Row[] }[]
  calculated: Record<string, number>
}
type Answer = { is?: Description; error?: string }

const asked = new WeakMap<RunRecord, Promise<Answer>>()
export function useDescription(record: RunRecord): Answer {
  const [answer, setAnswer] = useState<{ of: RunRecord } & Answer>()
  useEffect(() => {
    let current = true
    let wait = asked.get(record)
    if (!wait) asked.set(record, (wait = api.describe({ scenario: record.scenario, ...(record.vehicle && { vehicle: record.vehicle }) }).then((is) => ({ is }), (e) => ({ error: String(e) }))))
    void wait.then((a) => current && setAnswer({ of: record, ...a }))
    return () => { current = false }
  }, [record])
  return answer?.of === record ? answer : {}
}

/** Rows under the part of the craft they belong to: its engine, its legs. */
export function grouped(rows: Row[]) {
  const parts = new Map<string, (Row & ReturnType<typeof naming>)[]>()
  for (const row of rows) {
    const [key, ...above] = row.path.split('.').reverse()
    // vehicle.engine.isp_s and scenario.lander.engine.isp_s both belong to the engine.
    const inside = above.reverse().slice(row.path.startsWith('vehicle.') ? 1 : 2).map((k) => naming(k).label).join(' ')
    parts.set(inside, [...(parts.get(inside) ?? []), { ...row, ...naming(key!) }])
  }
  return [...parts]
}
