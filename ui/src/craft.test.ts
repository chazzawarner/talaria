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
