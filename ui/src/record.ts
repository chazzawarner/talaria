/** Reads a run record. Refuses what it does not understand instead of showing it as fine. */

export type Check = { name: string; value: number; limit: number; unit: string; passed: boolean }
export type Verdict = { passed: boolean; reason: string }

export type RunRecord = {
  name: string
  description: string
  frame: string
  outcome: string
  verdict: Verdict
  checks: Check[]
  guidance: { algorithm: string; status: string; final_time_s: number; solver: string; solver_status: string; iterations: number; message: string }
  physics: string
  time: number[]
  telemetry: Record<string, (number | boolean)[] | number[][]>
  start?: number[]
  target?: number[]
  glideHalfAngleDeg?: number
  thrustLimits?: [number, number]
  /** The vehicle's drawing hints, in metres. */
  body?: { radius: number; height: number }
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

export function parseRecord(text: string): RunRecord {
  const d: any = JSON.parse(text)
  if (d?.schema !== 'talaria.run/1') throw new Error(`Unknown record type: ${d?.schema ?? 'none'}`)
  if (typeof d.passed !== 'boolean' || typeof d.outcome !== 'string' || !Array.isArray(d.checks))
    throw new Error('The record has no result')
  for (const c of d.checks)
    if (typeof c.passed !== 'boolean' || typeof c.name !== 'string') throw new Error('A check has no result')
  const { time_s: time = [], ...telemetry } = d.telemetry ?? {}
  for (const [name, rows] of Object.entries({ time_s: time, ...telemetry })) {
    if (!Array.isArray(rows) || rows.length !== time.length) throw new Error(`${name} does not have one row per time`)
    if (!finite(rows)) throw new Error(`${name} has a value that is not a number`)
  }
  if (time.some((t: number, i: number) => i > 0 && t < time[i - 1])) throw new Error('Time runs backwards')
  const g = d.guidance
  const engine = d.vehicle?.engine
  return {
    name: d.scenario.name,
    description: d.scenario.description ?? '',
    frame: d.scenario.frame,
    outcome: d.outcome,
    verdict: judge({ outcome: d.outcome, passed: d.passed, total: d.checks.length, failed: d.checks.filter((c: Check) => !c.passed).length }),
    checks: d.checks,
    guidance: { algorithm: g.algorithm, status: g.status, final_time_s: g.final_time_s, solver: g.diagnostics.solver, solver_status: g.diagnostics.solver_status, iterations: g.diagnostics.iterations, message: g.diagnostics.message },
    physics: d.backend?.backend ?? 'not recorded',
    time,
    telemetry,
    start: d.scenario.initial?.position_m,
    target: d.scenario.target?.position_m,
    glideHalfAngleDeg: d.scenario.constraints?.glide_slope_half_angle_deg ?? undefined,
    body: d.vehicle?.visual && { radius: d.vehicle.visual.body_radius_m, height: d.vehicle.visual.body_height_m },
    thrustLimits: engine?.max_thrust_n !== undefined ? [engine.min_thrust_n, engine.max_thrust_n] : undefined,
  }
}

/** The time axis runs to the planned end, so a flight that stopped early visibly stops early. */
export const endTime = (r: RunRecord) => Math.max(r.guidance.final_time_s, r.time.at(-1) ?? 0)
