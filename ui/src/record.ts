/** Reads a run record. Refuses what it does not understand instead of showing it as fine. */

export type Check = { name: string; value: number; limit: number; unit: string; passed: boolean }
export type Verdict = { passed: boolean; reason: string }
export type Rows = (number | boolean)[] | number[][]
export type Telemetry = Record<string, Rows>

export type RunRecord = {
  /** What kind of experiment this was. Landing came first and has its own file format. */
  problem: string
  name: string
  description: string
  frame: string
  outcome: string
  verdict: Verdict
  checks: Check[]
  /** Headline numbers the library worked out, with the unit in each name. */
  results: Record<string, number>
  /** None where the problem has no plan to make. */
  guidance?: { algorithm: string; status: string; solver: string; solver_status: string; iterations: number; message: string }
  physics: string
  time: number[]
  telemetry: Telemetry
  /** A plan recorded at its own times instead of at the flight's rows. */
  plan?: { time: number[]; telemetry: Telemetry }
  /** Every plan guidance made, the first and those it changed to in flight, where it changed to any. */
  plans?: { start: number; path: number[][] }[]
  plannedEnd?: number
  /** The inputs as recorded. `scene.ts` and `signals.ts` look up sizes and limits here. */
  scenario: any
  vehicle?: any
}

/** A run passes only if the record says so and its own checks agree. Doubt is a failure. */
export function judge(r: { outcome: string; passed: boolean; total: number; failed: number; error?: string | null }): Verdict {
  if (r.error) return { passed: false, reason: 'record unreadable' }
  const outcome = r.outcome.replaceAll('_', ' ')
  if (!r.passed) return { passed: false, reason: outcome }
  if (r.failed > 0) return { passed: false, reason: 'record contradicts its checks' }
  if (r.total === 0) return { passed: false, reason: 'no checks ran' }
  return { passed: true, reason: outcome }
}

const finite = (v: unknown): boolean =>
  Array.isArray(v) ? v.every(finite) : typeof v === 'boolean' || (typeof v === 'number' && Number.isFinite(v))

function table(rows: any): { time: number[]; telemetry: Telemetry } {
  const { time_s: time = [], ...telemetry } = rows ?? {}
  for (const [name, column] of Object.entries({ time_s: time, ...telemetry })) {
    if (!Array.isArray(column) || column.length !== time.length) throw new Error(`${name} does not have one row per time`)
    if (!finite(column)) throw new Error(`${name} has a value that is not a number`)
  }
  if (time.some((t: number, i: number) => i > 0 && t < time[i - 1])) throw new Error('Time runs backwards')
  return { time, telemetry }
}

function plansOf(d: any): RunRecord['plans'] {
  if (!d.plans?.length) return
  const all = [{ start_s: 0, ...d.guidance.reference }, ...d.plans]
  return all.map((p) => {
    if (!Number.isFinite(p.start_s) || !Array.isArray(p.position_m) || !p.position_m.length || !finite(p.position_m)) throw new Error('A plan made in flight cannot be read')
    return { start: p.start_s, path: p.position_m }
  })
}

export function parseRecord(text: string): RunRecord {
  const d: any = JSON.parse(text)
  const landing = d?.schema === 'talaria.run/1'
  if (!landing && d?.schema !== 'talaria.record/1') throw new Error(`Unknown record type: ${d?.schema ?? 'none'}`)
  if (!landing && typeof d.problem !== 'string') throw new Error('The record does not say what problem it solves')
  if (typeof d.passed !== 'boolean' || typeof d.outcome !== 'string' || !Array.isArray(d.checks))
    throw new Error('The record has no result')
  for (const c of d.checks)
    if (typeof c.passed !== 'boolean' || typeof c.name !== 'string') throw new Error('A check has no result')
  const g = d.guidance
  const reference = !landing && g?.reference
  return {
    problem: landing ? 'landing' : d.problem,
    name: d.scenario.name,
    description: d.scenario.description ?? '',
    frame: d.scenario.frame ?? '',
    outcome: d.outcome,
    verdict: judge({ outcome: d.outcome, passed: d.passed, total: d.checks.length, failed: d.checks.filter((c: Check) => !c.passed).length }),
    checks: d.checks,
    results: d.results ?? {},
    guidance: g ? { algorithm: g.algorithm, status: g.status, solver: g.diagnostics.solver, solver_status: g.diagnostics.solver_status, iterations: g.diagnostics.iterations, message: g.diagnostics.message } : undefined,
    physics: d.backend?.backend ?? 'not recorded',
    ...table(d.telemetry),
    plan: reference ? table(reference) : undefined,
    plans: plansOf(d),
    // Guidance that changes its mind may change when it means to land.
    plannedEnd: landing ? (d.replans?.findLast((e: any) => e.event === 'started')?.plan_end_s ?? g.final_time_s) : d.results?.final_time_s,
    scenario: d.scenario,
    vehicle: d.vehicle,
  }
}

/** The time axis runs to the planned end, so a flight that stopped early visibly stops early. */
export const endTime = (r: RunRecord) => Math.max(r.plannedEnd ?? 0, r.time.at(-1) ?? 0)
