import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { blank, changes, problem, settings, type ScenarioFile } from './settings'

const file: ScenarioFile = JSON.parse(readFileSync('tests/scenario.json', 'utf8'))
const all = settings(file, 'gfold')
const at = (path: string) => all.find((s) => s.path === path)!

test('every number in the scenario and vehicle is a setting, except drawing hints', () => {
  const numbers = (v: unknown, path: string): string[] =>
    typeof v === 'number' || v === null || (Array.isArray(v) && v.every((x) => typeof x === 'number')) ? [path]
      : v && typeof v === 'object' ? Object.entries(v).flatMap(([k, x]) => numbers(x, `${path}.${k}`)) : []
  const expected = [...numbers(file.files.scenario, 'scenario'), ...numbers(file.files.vehicle, 'vehicle')]
    .filter((p) => !p.startsWith('vehicle.visual')).map((p) => p.replace('final_time.search_s', 'final_time'))
  expect(all.map((s) => s.path).sort()).toEqual(expected.sort())
})

test('units and limits come from the library', () => {
  expect(at('scenario.initial.velocity_m_s')).toMatchObject({ label: 'Velocity', unit: 'm/s', parts: ['East', 'North', 'Up'] })
  expect(at('scenario.guidance.gravity_m_s2').unit).toBe('m/s²')
  expect(at('scenario.control.period_ms')).toMatchObject({ unit: 'ms', limits: { whole: true, above: 0 } })
  const angle = at('scenario.constraints.glide_slope_half_angle_deg')
  if (angle.kind !== 'number') throw new Error()
  expect([0, 45, 90, null].map((v) => problem(v, angle.limits))).toEqual(['must be above 0', '', 'must be below 90', ''])
})

test('an untouched scenario sends no changes, and an undone edit is no edit', () => {
  expect(changes(file, all, {}).send).toEqual({})
  expect(changes(file, all, { 'scenario.initial.position_m': [300, -150, 1500] }).send).toEqual({})
})

test('an edited run is renamed and says what changed', () => {
  const time = at('scenario.final_time')
  if (time.kind !== 'choice') throw new Error()
  expect(time.options.map(blank)).toEqual([{ fixed_s: null }, { search_s: [null, null] }])
  const { send } = changes(file, all, { 'vehicle.engine.max_thrust_n': 15000, 'scenario.final_time': { fixed_s: 45 } })
  expect(send).toEqual({
    'vehicle.engine.max_thrust_n': 15000,
    'scenario.final_time': { fixed_s: 45 },
    'scenario.name': 'mars_descent_min_fuel_edited',
    'scenario.description': 'Edited from mars_descent_min_fuel. Flight Time: fixed 45 s (was search (20, 80) s). Vehicle, Max Thrust: 15000 N (was 22000 N).',
    'vehicle.id': 'mars_demo_v1_edited',
  })
})

test("another algorithm does not get the first one's options", () => {
  expect(settings(file, 'polynomial').map((s) => s.path)).not.toContain('scenario.guidance.config.intervals')
  expect(changes(file, settings(file, 'polynomial'), { 'scenario.guidance.config.intervals': 50 }).send).toEqual({})
})
