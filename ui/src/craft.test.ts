import { readdirSync, readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { drawn, marks, moved, type Part, partsOf, sliders } from './craft'
import { drawingOf } from './problem'
import { parseRecord } from './record'
import { sceneOf } from './scene'

const read = (folder: string, name: string) => readFileSync(`tests/${folder}/${readdirSync(`tests/${folder}`).find((f) => f.startsWith(name))}`, 'utf8')
const run = (name: string) => parseRecord(read('fixtures', name))
const parts = (name: string) => partsOf(JSON.parse(read('descriptions', name)))
const names = (of: Part[]): unknown[] => of.map((p) => (p.parts.length ? [p.label, names(p.parts)] : p.label))
const lander = (name: string) => { const r = run(name); return { r, c: sceneOf(r)!.craft[0]! } }

test('a craft is a tree of its parts, and no number is lost', () => {
  expect(names(parts('docking'))).toEqual([['Chaser', ['Port', 'Body', 'Capture Ring']], ['Target', ['Port', 'Body']]])
  expect(names(parts('attitude_landing'))).toEqual([['Lander', ['Engine', 'Body', 'Calculated']]])
  const [ghost] = parts('lunar_landing')
  expect(ghost!.parts.find((p) => p.label === 'Thrusters')!.parts.map((p) => drawn(p.id))).toEqual([0, 1, 2, 3, 4, 5, 6, 7].map((i) => `rcs/${i}`))
  for (const file of readdirSync('tests/descriptions')) {
    const is = JSON.parse(read('descriptions', file))
    const all = (of: Part[]): string[] => of.flatMap((p) => [...p.rows.map((r) => r.path), ...all(p.parts)])
    const told = is.craft.flatMap((c: any) => c.values.map((v: any) => v.path)).filter((p: string) => !p.endsWith('.visual'))
    expect(new Set(all(partsOf(is)))).toEqual(new Set([...told, ...(is.craft.length ? Object.keys(is.calculated) : [])]))
  }
})

test('a hand moves parts only as far as the scenario lets them go', () => {
  const { r, c } = lander('szmuk2018')
  expect(sliders(r, c).map((s) => [s.id, s.min, s.max])).toEqual([['thrust', 3711, 18555], ['swivel', 0, 20], ['around', 0, 360]])
  const { push } = moved(r, c, { thrust: 1e9, swivel: 90, around: 90 })
  expect(push!.share).toBe(1)
  expect(push!.dir[1]).toBeCloseTo(Math.sin((20 * Math.PI) / 180))
  expect(Math.hypot(...push!.dir)).toBeCloseTo(1)
  expect(moved(r, c, {}).push!.share).toBeCloseTo(0.2) // It cannot be turned off.

  const down = lander('mars_touchdown-')
  expect(moved(down.r, down.c, { legs: 9 }).shape).toMatchObject({ stroke: [[0.4, 0.4, 0.4, 0.4]] })
  const ghost = lander('blue_ghost')
  expect(moved(ghost.r, ghost.c, { main: 1100, rcs: 200 }).shape).toMatchObject({ main: [1], rcs: [Array(8).fill(1)] })
  const dock = lander('docking-')
  expect(moved(dock.r, dock.c, { ring: 0.1 }).shape).toMatchObject({ ring: { reach: [3.5 + 0.3 - 0.1] } })
  expect(sliders(dock.r, sceneOf(dock.r)!.craft[1]!)).toEqual([]) // Nothing on the target moves.
})

test('only what is recorded is marked', () => {
  const point = lander('mars_descent_min_fuel')
  expect(marks(point.r, point.c)).toMatchObject({ centre: undefined, swivel: undefined, contact: [] })
  const turning = lander('szmuk2018')
  const m = marks(turning.r, turning.c)
  expect(m.centre![2] - m.swivel!.at[2]).toBeCloseTo(turning.r.scenario.lander.engine.below_centre_m)
  const down = lander('mars_touchdown-')
  for (const c of marks(down.r, down.c).contact) expect([Math.hypot(c.at[0], c.at[1]), c.at[2]]).toEqual([2, -1.8])
})

test('a problem is drawn from what it gives, whether or not it was flown', () => {
  expect(drawingOf(run('mars_descent_infeasible'))).toMatchObject({ start: [300, -150, 1500], velocity: [-10, 5, -65], target: [0, 0, 0], craft: [] })
  expect(drawingOf(run('szmuk2018'))).toMatchObject({ glideHalfAngleDeg: expect.any(Number), craft: [] }) // Guidance chose its attitude.
  expect(drawingOf(run('carter1991'))).toMatchObject({ start: [1000, 0, 0], velocity: undefined, arrival: [0, 0, expect.closeTo(0.483, 3)], up: -1 })
  expect(drawingOf(run('docking-'))).toMatchObject({ capture: { from: [-4.3, 0, 0], to: [-9.3, 0, 0], radius: 0.1 } })
  // The same however the flight went.
  const [weak, good] = ['mars_descent_weak', 'mars_descent_min'].map((n) => drawingOf(run(n))!)
  expect(weak).toEqual(good)
})

test('every modelled craft can be marked, and moved only if its parts can be', () => {
  for (const [name, jets, contact] of [['crew_dragon_demo2', [12, 0], 1], ['artemis_iii_docking', [null, null], 1], ['starship_refuelling-', [null, null], 0], ['clearspace_1_proba_1', [null, 0], 0], ['starship_flight15', [3], 0]] as const) {
    const r = run(name)
    sceneOf(r)!.craft.forEach((c, i) => {
      const m = marks(r, c)
      if (jets[i] === null) expect(m.thrust.length).toBeGreaterThan(0)
      else expect(m.thrust).toHaveLength(jets[i]!)
      for (const t of m.thrust) if (t.out) expect(Math.hypot(...t.out)).toBeCloseTo(1)
      expect(m.contact).toHaveLength(contact)
      expect(m.sizes.length).toBeGreaterThan(0)
      for (const s of m.sizes) expect(Math.hypot(...s.from.map((v, j) => v - s.to[j]!))).toBeCloseTo(s.metres)
      expect(sliders(r, c)).toEqual([])
      expect(moved(r, c, {}).shape).toEqual(c.shape)
    })
  }
  const flat = (of: Part[]): string[] => of.flatMap((p) => [p.label, ...flat(p.parts)])
  expect(flat(parts('orbital_capture'))).toEqual(expect.arrayContaining(['Arm 1', 'Link 3', 'Thruster 12']))
  expect(names(parts('orbital_refuelling')).length).toBe(1)
})

test('the sky crane is marked at every engine, the rover at every wheel, and both can be moved by hand', () => {
  const r = run('perseverance-')
  const [stage, rover] = sceneOf(r)!.craft as [ReturnType<typeof lander>['c'], ReturnType<typeof lander>['c']]
  const [m, w] = [marks(r, stage), marks(r, rover)]
  expect(m.thrust.map((t) => t.part)).toEqual([0, 1, 2, 3, 4, 5, 6, 7].map((i) => `engines/layout/${i}`))
  // The outer engines lean out, away from the rover.
  for (const t of m.thrust) { expect(Math.hypot(...t.out!)).toBeCloseTo(1); expect(t.out![1] * t.at[1]).toBeGreaterThan(0) }
  expect(w.contact.map((c) => c.at)).toEqual([[1.165, 1.0625, -0.85], [0, 1.0625, -0.85], [-1.095, 1.0625, -0.85], [1.165, -1.0625, -0.85], [0, -1.0625, -0.85], [-1.095, -1.0625, -0.85]])
  for (const s of [...m.sizes, ...w.sizes]) expect(Math.hypot(...s.from.map((v, j) => v - s.to[j]!))).toBeCloseTo(s.metres)
  expect(w.sizes.map((s) => s.metres)).toEqual([expect.closeTo(2.26, 9), 2.125])
  expect([...sliders(r, stage), ...sliders(r, rover)].map((s) => [s.id, s.min, s.max])).toEqual([['thrust', 30, 3200], ['fold', 0, 35]])
  expect(moved(r, stage, { thrust: 5000 }).shape).toMatchObject({ thrust: [Array(8).fill(3200)] })
  expect(moved(r, rover, {}).shape).toMatchObject({ legs: [[0, 35, -35, 35, 0, 35, -35, 35]] }) // Down, as recorded.
  expect(moved(r, rover, { fold: 99 }).shape).toMatchObject({ legs: [[0, 0, -0, 0, 0, 0, -0, 0]] })
  expect(names(parts('sky_crane')).map((p) => (p as [string])[0])).toEqual(['Stage', 'Rover'])
  expect(drawingOf(r)).toMatchObject({ start: r.scenario.initial.position_m, velocity: r.scenario.initial.velocity_m_s, target: [0, 0, 0], craft: [] })
  r.scenario.ground.slope_deg = 20
  expect(drawingOf(r)).toMatchObject({ slope: (20 * Math.PI) / 180, downhill: (50 * Math.PI) / 180 })
})

test('a problem in orbit is drawn with what is aimed for, and a catch with the arms', () => {
  expect(drawingOf(run('crew_dragon_demo2'))).toMatchObject({ target: [0, 0, 0] })
  expect(drawingOf(run('crew_dragon_demo2'))!.size).toBeGreaterThan(300)
  const d = drawingOf(run('starship_flight15'))!
  expect(d.target![2]).toBe(129)
  expect(Math.hypot(d.target![0], d.target![1])).toBeCloseTo(24)
  expect(d.start[2] - d.target![2]).toBeGreaterThan(2500)
})

test('a stage whose engines are all on one side is still marked', () => {
  const { r, c } = lander('perseverance-')
  if (c.shape.kind !== 'model' || c.shape.model !== 'sky_crane') throw new Error('not the stage')
  const shape = { ...c.shape, jets: c.shape.jets.map((j) => ({ ...j, position_m: [j.position_m[0], Math.abs(j.position_m[1]), j.position_m[2]] as [number, number, number] })) }
  expect(marks(r, { ...c, shape }).thrust).toHaveLength(8)
  expect(marks(r, { ...c, shape }).sizes).toEqual([])
  expect(marks(r, c).sizes).toHaveLength(1)
})
