import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { events } from './events'
import { precise, reading, ticks, titled } from './format'
import { judge, parseRecord } from './record'
import { pointing, signals, valueAt } from './signals'

const text = (f: string) => readFileSync(`tests/fixtures/${f}.json`, 'utf8')
const PASS = text('mars_descent_min_fuel-gfold-29dbdb85')
const CRASH = text('mars_descent_weak_engine-gfold-8d528b73')
const REFUSED = text('mars_descent_infeasible-gfold-6ec842fd')
const edit = (s: string, f: (d: any) => void) => { const d = JSON.parse(s); f(d); return JSON.stringify(d) }

describe('verdict', () => {
  it('follows the record', () => {
    expect(parseRecord(PASS).verdict).toEqual({ passed: true, reason: 'target reached' })
    expect(parseRecord(CRASH).verdict).toEqual({ passed: false, reason: 'crashed' })
    expect(parseRecord(REFUSED).verdict).toEqual({ passed: false, reason: 'guidance failed' })
  })
  it('never passes on doubt', () => {
    expect(parseRecord(edit(PASS, (d) => { d.checks[3].passed = false })).verdict.passed).toBe(false)
    expect(parseRecord(edit(PASS, (d) => { d.checks = [] })).verdict.passed).toBe(false)
    expect(judge({ outcome: 'target_reached', passed: true, total: 3, failed: 0, error: 'torn' }).passed).toBe(false)
  })
  it('refuses records it does not understand', () => {
    expect(() => parseRecord(edit(PASS, (d) => { d.schema = 'talaria.run/2' }))).toThrow(/Unknown record type/)
    expect(() => parseRecord(edit(PASS, (d) => { delete d.passed }))).toThrow(/no result/)
    expect(() => parseRecord(edit(PASS, (d) => { d.telemetry.mass_kg.pop() }))).toThrow(/mass_kg/)
    expect(() => parseRecord(PASS.slice(0, 5000))).toThrow()
  })
})

describe('signals', () => {
  const r = parseRecord(CRASH)
  const by = (key: string) => signals(r).find((s) => s.key === key)!
  it('shows recorded values untouched', () => {
    const raw = JSON.parse(CRASH).telemetry
    expect(by('position_m').values[2]![500]).toBe(raw.position_m[500][2])
    expect(by('position_m').derived).toBeUndefined()
  })
  it('labels what it calculates, and agrees with the vehicle', () => {
    const thrust = by('thrust')
    expect(thrust.derived).toBeTruthy()
    // This engine was flown 10% weak, so applied is 0.9 of the command.
    expect(valueAt(thrust, 0, 800)! / thrust.under![0]![800]!).toBeCloseTo(0.9, 9)
    expect(by('propellant').values[0]!.at(-1)).toBeCloseTo(78.5, 1)
  })
  it('does not present the end marker as zero thrust', () => {
    expect(valueAt(by('thrust'), 0, r.time.length - 1)).toBeUndefined()
    expect(valueAt(by('thrust'), 0, r.time.length - 2)).toBeGreaterThan(1000)
  })
  it('offers signals it has never seen', () => {
    const s = signals(parseRecord(edit(CRASH, (d) => { d.telemetry.attitude_quat = d.telemetry.time_s.map(() => [1, 0, 0, 0]) }))).find((x) => x.key === 'attitude_quat')!
    expect([s.label, s.parts.length, s.shown]).toEqual(["attitude_quat", 4, true])
  })
  it('has none for a run that never flew', () => expect(signals(parseRecord(REFUSED))).toEqual([]))
})

describe('events', () => {
  const of = (s: string) => events(parseRecord(s))
  it('marks how a flight ended, and a plan it did not finish', () => {
    expect(of(PASS).map((e) => e.label)).toEqual(['Target Reached', 'Top Speed'])
    expect(of(CRASH).map((e) => [e.label, !!e.failed, e.row !== undefined])).toEqual([['Crashed', true, true], ['Top Speed', false, true], ['Plan Ends', false, false]])
    expect(of(REFUSED)).toEqual([])
  })
  it('puts top speed where the recorded velocity is largest', () => {
    const raw = JSON.parse(CRASH).telemetry.velocity_m_s.map((v: number[]) => Math.hypot(...v))
    expect(raw[of(CRASH)[1]!.row!]).toBe(Math.max(...raw))
  })
  it('marks recorded saturation', () =>
    expect(of(edit(CRASH, (d) => { d.telemetry.saturated[700] = true })).find((e) => e.label === 'Thrust Saturated')!.row).toBe(700))
})

it('formats', () => {
  expect(titled('capture: closing speed from 0.075 m/s')).toBe('Capture: Closing Speed From 0.075 m/s')
  expect([reading(-0.001), reading(20945.3), precise(3.89e-11), precise(0.5)]).toEqual(['0.00', '20945', '3.89e-11', '0.5'])
  expect(ticks(23.37, 8)).toEqual([0, 5, 10, 15, 20])
})

describe('attitude and throttle', () => {
  it('points along the recorded force, and keeps the last direction when there is none', () => {
    const r = parseRecord(edit(PASS, (d) => { d.telemetry.applied_force_n[5] = [3, 0, 4]; d.telemetry.applied_force_n[6] = [0, 0, 0] }))
    expect(pointing(r)[5]).toEqual([0.6, 0, 0.8])
    expect(pointing(r)[6]).toEqual([0.6, 0, 0.8])
    const of = (key: string) => signals(r).find((s) => s.key === key)!
    expect(of('tilt').values[0]![5]).toBeCloseTo(36.87, 2)
    expect(of('throttle').values[0]![5]).toBeCloseTo((100 * 5) / 22000, 9)
    expect([of('tilt'), of('throttle')].every((s) => s.derived)).toBe(true)
  })
})
