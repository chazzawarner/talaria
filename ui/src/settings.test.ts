import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { blank, changes, partProblem, problem, settings, type ScenarioFile } from './settings'

const file: ScenarioFile = JSON.parse(readFileSync('tests/scenario.json', 'utf8'))
const all = settings(file, 'gfold')
const others = ['docking', 'mars_touchdown', 'szmuk2018_out_of_plane', 'carter1991_case3', 'blue_ghost_m1', 'crew_dragon_demo2', 'starship_flight15', 'starship_refuelling', 'artemis_iii_docking', 'mars_descent_noisy', 'clearspace_1_proba_1', 'perseverance'].map((n) => JSON.parse(readFileSync(`tests/scenarios/${n}.json`, 'utf8')) as ScenarioFile)
const at = (path: string) => all.find((s) => s.path === path)!

/** Readings from the real flight are evidence, not settings. Neither is a list with nothing in it, nor a whole part that is left out. */
const NOT_SET = /\.pair$|\.target\.thrusters$|\.retargets$|\.dead_engines$|\.reference($|\.)/

test('every number in the scenario and vehicle is a setting, except drawing hints and measurements', () => {
  const numbers = (v: unknown, path: string): string[] =>
    typeof v === 'number' || v === null || (Array.isArray(v) && v.every((x) => typeof x === 'number' || x === null)) ? [path]
      : v && typeof v === 'object' ? Object.entries(v).flatMap(([k, x]) => numbers(x, `${path}.${k}`)) : []
  for (const f of [file, ...others]) {
    const expected = [...numbers(f.files.scenario, 'scenario'), ...numbers(f.files.vehicle, 'vehicle')]
      .filter((p) => !p.includes('.visual.') && !NOT_SET.test(p)).map((p) => p.replace(/final_time\.(search|fixed)_s/, 'final_time'))
      // A list that may hold any number of numbers is set one at a time.
      .flatMap((p) => (p.endsWith('.around_deg') ? [`${p}.0`, `${p}.1`] : [p]))
    expect(settings(f, f.files.scenario.guidance?.algorithm ?? '').map((s) => s.path).sort()).toEqual(expected.sort())
  }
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

test('parts and units of the other problems say what they are', () => {
  const [docking, touchdown, attitude, rendezvous] = others.map((f) => (path: string) => settings(f, '').find((s) => s.path === `scenario.${path}`)!)
  expect(docking!('mechanism.stiffness_n_m').unit).toBe('N/m')
  expect(docking!('chaser.max_torque_n_m').unit).toBe('N m')
  expect(docking!('initial.lateral_m')).toMatchObject({ parts: ['y', 'z'], unit: 'm', group: 'Start' })
  expect(docking!('capture_limits.closing_m_s')).toMatchObject({ parts: ['From', 'To'], unit: 'm/s', group: 'Capture Limits' })
  // About the body's axes, so not East, North and Up.
  expect(touchdown!('lander.inertia_kg_m2')).toMatchObject({ parts: ['x', 'y', 'z'], unit: 'kg m²' })
  expect(touchdown!('initial.velocity_m_s')).toMatchObject({ parts: ['East', 'North', 'Up'] })
  expect(rendezvous!('initial.position_m')).toMatchObject({ parts: ['x', 'y', 'z'] })
  expect(attitude!('initial.attitude_deg')).toMatchObject({ kind: 'vector', optional: true })
})

test('a vector that may be left out is left out whole or filled in whole', () => {
  const f = { limits: [0, 1, 2].map(() => ({ whole: false, optional: false })), optional: true }
  expect(partProblem(null, 0, f)).toBe('')
  expect([0, 1].map((i) => partProblem([null, 2, null], i, f))).toEqual(['enter a number', ''])
})

test('an edited scenario without a vehicle is renamed too', () => {
  const [docking] = others
  const { send } = changes(docking!, settings(docking!, ''), { 'scenario.chaser.mass_kg': 9000 })
  expect(send).toEqual({ 'scenario.chaser.mass_kg': 9000, 'scenario.name': 'docking_edited', 'scenario.description': 'Edited from docking. Chaser, Mass: 9000 kg (was 10000 kg).' })
})

test('what is inside a list can be set: each phase of a flight has its own group, in the order flown', () => {
  const moon = others[4]!
  const all = settings(moon, '')
  const at = (path: string) => all.find((s) => s.path === `scenario.${path}`)!
  const phases = [...new Set(all.map((s) => s.group))].filter((g) => ['Braking', 'Pitch Over', 'Terminal Guidance'].includes(g))
  expect(phases).toEqual(['Braking', 'Pitch Over', 'Terminal Guidance'])
  expect(at('flight.phases.1.target_m')).toMatchObject({ group: 'Pitch Over', label: 'Target', unit: 'm', parts: ['East', 'North', 'Up'], was: [-95, -70, 500] })
  expect(at('flight.phases.0.duration_s')).toMatchObject({ was: null, limits: { above: 0, optional: true } })
  expect(at('flight.phases.0.time_weight_m2_s4').unit).toBe('m²/s⁴')
  expect(at('flight.phases.2.retargets.1.target_m')).toMatchObject({ group: 'Terminal Guidance', label: 'Retarget 2 Target', parts: ['East', 'North'], was: [0, 0] })
  expect(at('lander.rcs.positions_m.3')).toMatchObject({ group: 'Lander', label: 'Position 4', parts: ['x', 'y'], unit: 'm' })
  const { send } = changes(moon, all, { 'scenario.flight.phases.1.duration_s': 50 })
  expect(send).toEqual({ 'scenario.flight.phases.1.duration_s': 50, 'scenario.name': 'blue_ghost_m1_edited', 'scenario.description': 'Edited from blue_ghost_m1. Pitch Over, Duration: 50 s (was 60 s).' })
})

test("a docking in orbit names its phases, its thrusters and both craft's parts", () => {
  const dragon = others[5]!
  const all = settings(dragon, '')
  const at = (path: string) => all.find((s) => s.path === `scenario.${path}`)!
  const groups = [...new Set(all.map((s) => s.group))]
  expect(groups).toEqual(expect.arrayContaining(['Orbit', 'Chaser', 'Target', 'Docking Ring', 'Capture Limits', 'Waypoint 0', 'Transfer', 'Manual Test', 'Final Approach', 'Pass Limits']))
  expect(at('flight.phases.7.speed_m_s')).toMatchObject({ group: 'Final Approach', label: 'Speed', unit: 'm/s', was: 0.08 })
  expect(at('flight.phases.1.to_m')).toMatchObject({ group: 'Transfer', parts: ['x', 'y', 'z'] })
  expect(at('chaser.thrusters.layout.3.exhaust')).toMatchObject({ group: 'Chaser', label: 'Thruster 4 Exhaust', parts: ['x', 'y', 'z'] })
  expect(at('mechanism.tilt_damping_n_m_s_rad')).toMatchObject({ label: 'Tilt Damping', unit: 'N m s/rad' })
  expect(all.filter((s) => !s.label.trim()).map((s) => s.path)).toEqual([])
  expect(new Set(all.map((s) => `${s.group} ${s.label} ${s.unit}`)).size).toBe(all.length)
})

test("a tower catch names its engine phases, and the ship's and the tower's parts", () => {
  const all = settings(others[6]!, '')
  const at = (path: string) => all.find((s) => s.path === `scenario.${path}`)!
  expect([...new Set(all.map((s) => s.group))]).toEqual(expect.arrayContaining(['Start', 'Ship', 'Tower', 'Air', 'Three Engines', 'Two Engines', 'Pass Limits', 'Actual Conditions']))
  expect(at('flight.phases.0.target_m')).toMatchObject({ parts: ['Along The Arms', 'Across', 'Up'], was: [null, 0, 110], optional: false })
  expect((at('flight.phases.0.target_m') as unknown as { limits: { optional: boolean }[] }).limits.map((l) => l.optional)).toEqual([true, false, false])
  expect(at('air.wind_m_s')).toMatchObject({ parts: ['East', 'North', 'Up'] })
  expect(at('tower.stiffness_n_m')).toMatchObject({ group: 'Tower', unit: 'N/m' })
  expect(at('ship.shape.aft.folded_deg')).toMatchObject({ group: 'Ship', unit: '°', was: 80 })
  expect(all.filter((s) => !s.label.trim()).map((s) => s.path)).toEqual([])
  const names = all.map((s) => `${s.group} | ${s.label} | ${s.unit}`)
  expect(names.filter((n, i) => names.indexOf(n) !== i)).toEqual([])
})

test('a docking that flies on as one has settings for both craft and for the joined flight', () => {
  const all = settings(others[8]!, '')
  const at = (path: string) => all.find((s) => s.path === `scenario.${path}`)!
  expect(at('pair.turn_deg')).toMatchObject({ group: 'Joined Flight', label: 'Turn', unit: '°', parts: ['x', 'y', 'z'], was: [0, 0, 15] })
  expect(at('pair.acceleration_deg_s2')).toMatchObject({ group: 'Joined Flight', label: 'Turn Acceleration', unit: '°/s²' })
  expect(at('target.thrusters.layout.11.exhaust')).toMatchObject({ group: 'Target', label: 'Thruster 12 Exhaust' })
  expect(at('target.start_rate_deg_s')).toMatchObject({ group: 'Target', unit: '°/s' })
  expect(at('gates.hooks.bending_n_m')).toMatchObject({ group: 'Pass Limits', unit: 'N m' })
  expect(all.filter((s) => !s.label.trim()).map((s) => s.path)).toEqual([])
  const names = all.map((s) => `${s.group} | ${s.label} | ${s.unit}`)
  expect(names.filter((n, i) => names.indexOf(n) !== i)).toEqual([])
})

test('settings of a catch are named by what they do, and those of each kind of arm are a group', () => {
  const all = settings(others.at(-2)!, '')
  const at = (path: string) => all.find((s) => s.path === `scenario.${path}`)!
  expect(at('chaser.arms.0.links.1.closed_deg')).toMatchObject({ group: 'Capture Arms', label: 'Link 2 Closed', unit: '°' })
  expect(at('chaser.arms.1.forward_m').group).toBe('Blocker Arms')
  expect(at('target.tumble_deg_s')).toMatchObject({ group: 'Target', label: 'Tumble', unit: '°/s' })
  expect([at('believed.mass_kg').group, at('closing.gripping_s').group, at('stop.rest_s').group]).toEqual(['Assumed Target', 'Closing The Arms', 'Joined Flight'])
  const names = all.map((s) => `${s.group}, ${s.label}`)
  expect(names.filter((n, i) => names.indexOf(n) !== i)).toEqual([])
})

test('the settings of a sky crane say which engine, which leg and which part of the flight', () => {
  const all = settings(others.at(-1)!, '')
  const of = (path: string) => { const s = all.find((x) => x.path === `scenario.${path}`)!; return [s.group, s.label, s.unit, 'parts' in s ? s.parts : undefined] }
  expect(of('stage.engines.layout.2.exhaust')).toEqual(['Descent Stage', 'Engine 3 Exhaust', '', ['x', 'y', 'z']])
  expect(of('rover.legs.wheels_ahead_m')).toEqual(['Rover', 'Wheels Ahead', 'm', ['Front', 'Middle', 'Rear']])
  expect(of('rover.eyes_m.1')).toEqual(['Rover', 'Bridle Eye 2', 'm', ['x', 'y', 'z']])
  expect(of('rover.legs.pivot_m')).toEqual(['Rover', 'Leg Pivot', 'm', ['Ahead', 'Up']])
  expect(of('flight.pay_out.duration_s')).toEqual(['Flight', 'Pay Out Duration', 's', undefined])
  expect(of('flight.hanging.steering')).toEqual(['Flight', 'Two Bodies Steering', '', undefined])
  expect(of('initial.position_m')).toEqual(['Start', 'Position', 'm', ['East', 'North', 'Up']])
  // Two settings of a group that share a name could not be told apart.
  const names = all.map((s) => `${s.group}, ${s.label}`)
  expect(names.filter((n, i) => names.indexOf(n) !== i)).toEqual([])
  expect(all.map((s) => s.label).filter((l) => l.includes('_'))).toEqual([])
})

test('how fast a throttle moves and how a bridle damps end alike, and are not in the same unit', () => {
  const landing = settings(others.find((f) => f.files.scenario.name === 'perseverance')!, '')
  const unit = (path: string) => landing.find((s) => s.path === path)!.unit
  expect(unit('scenario.stage.engines.slew_n_s')).toBe('N/s')
  expect(unit('scenario.bridles.damping_n_s')).toBe('N s')
})
