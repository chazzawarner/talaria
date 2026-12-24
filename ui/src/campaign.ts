/** Reads a campaign: one scenario flown many times. Refuses what it does not understand. Everything
 *  statistical in it was worked out by the library; nothing here estimates anything. */
import { titled } from './format'
import { axes, naming } from './units'

export type Interval = { value: number; low: number | null; high: number | null }
export type Member = { index: number; outcome: string; reason: string; passed: boolean; landing: [number, number] | null; results: Record<string, number> }
export type Zone = { centre_m: [number, number]; centre_error_m: [number, number]; ellipses: { chance: number; semi_axes_m: [number, number]; angle_deg: number; inside: number }[] }
/** The mean path, and across it at each point the two half-widths of an ellipse. From the target. */
export type Corridor = { centre: P[]; tubes: { chance: number; semi: [P, P][]; inside: number }[] }
type P = [number, number, number]
export type Campaign = {
  name: string
  description: string
  frame: string
  vary: { path: string; label: string; unit: string; kind: 'normal' | 'uniform'; by: number }[]
  runs: Member[]
  passed: number
  rate: Interval
  required?: number
  failures: { outcome: string; reason: string; runs: number; examples: number[] }[]
  results: { key: string; label: string; unit: string; values: number[]; quantiles: (Interval & { q: number })[] }[]
  zone?: Zone
  corridor?: Corridor
  glideHalfAngleDeg?: number
  bands: { key: string; label: string; unit: string; lines: number[][] }[]
  times: number[]
}

const part = (path: string, frame: string) => {
  const keys = path.split('.')
  const at = /^\d+$/.test(keys.at(-1)!) ? Number(keys.pop()) : undefined
  const { label, unit } = naming(keys.at(-1)!)
  return { label: at === undefined ? label : `${label} ${axes(frame)[at] ?? at + 1}`, unit }
}

export function parseCampaign(text: string): Campaign {
  const d: any = JSON.parse(text)
  if (d?.schema !== 'talaria.campaign_record/1') throw new Error(`Unknown campaign type: ${d?.schema ?? 'none'}`)
  const s = d.summary
  if (!Array.isArray(d.runs) || !d.runs.length || d.runs.some((r: any) => typeof r.passed !== 'boolean')) throw new Error('A run in the campaign has no result')
  const passed = d.runs.filter((r: any) => r.passed).length
  if (passed !== s.passed || d.runs.length !== s.runs) throw new Error('The campaign contradicts its own runs')
  const frame: string = d.inputs.scenario.frame ?? ''
  return {
    name: d.campaign.name, description: d.campaign.description ?? '', frame, runs: d.runs, passed, rate: s.pass_rate,
    required: d.campaign.required_pass_rate,
    vary: Object.entries<any>(d.campaign.vary).map(([path, v]) => ({ path, ...part(path, frame), kind: 'normal' in v ? 'normal' : 'uniform', by: v.normal ?? v.uniform })),
    failures: s.failures,
    results: Object.entries<any>(s.results).map(([key, r]) => ({
      ...naming(key), values: d.runs.flatMap((x: any) => (key in x.results ? [x.results[key]] : [])),
      quantiles: Object.entries<any>(r.quantiles).map(([q, i]) => ({ q: Number(q), ...i })),
    })),
    zone: s.landing_zone ?? undefined,
    // Older campaigns have none.
    corridor: d.corridor ? { centre: d.corridor.centre_m, tubes: d.corridor.tubes.map((t: any) => ({ chance: t.chance, semi: t.semi_axes_m, inside: t.inside })) } : undefined,
    glideHalfAngleDeg: d.inputs.scenario.constraints?.glide_slope_half_angle_deg ?? undefined,
    times: d.bands.time_s ?? [],
    bands: Object.entries<number[][]>(d.bands.signals ?? {}).map(([key, lines]) => ({ key, ...part(key, frame), lines })),
  }
}

/** Why runs failed, in words, without the name of the check's group. */
export const why = (f: { outcome: string; reason: string }) => `${titled(f.outcome)}${f.reason && f.reason !== f.outcome ? `: ${f.reason.replace(/^\w+: /, '')}` : ''}`

/** Equal bins across the values, about as many as the square root of how many there are. */
export function bins(values: number[]) {
  const [low, high] = [Math.min(...values), Math.max(...values)]
  const count = high > low ? Math.max(5, Math.min(40, Math.round(Math.sqrt(values.length) * 1.5))) : 1
  const width = (high - low) / count || 1
  const counts = Array<number>(count).fill(0)
  for (const v of values) counts[Math.min(count - 1, Math.floor((v - low) / width))]!++
  return { low, width, counts }
}
