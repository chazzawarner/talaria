/** What the library says a run's problem and craft are. It is asked once for each record. */
import { useEffect, useState } from 'react'
import { api } from './api'
import type { RunRecord } from './record'

type Value = number | string | boolean | (number | number[])[]
export type Row = { path: string; value: Value; source: string | null }
/** The standard form's parts, in the order they are read. */
export const ROLES = { minimise: 'Minimise', over: 'Over', dynamics: 'Dynamics', limits: 'Limits', start: 'Start', end: 'End', control: 'Control', succeeds: 'Succeeds If' }
export type Role = keyof typeof ROLES
export type Description = {
  /** `uses` names the symbols in it, as they are written in `symbols`. */
  equations: { role: Role; name: string; latex: string; uses: string[] }[]
  symbols: (Row & { latex: string; meaning: string })[]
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
