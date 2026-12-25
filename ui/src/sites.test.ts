import { readdirSync, readFileSync } from 'node:fs'
import { Vector3 } from 'three'
import { expect, test } from 'vitest'
import { drawingOf } from './problem'
import { events } from './events'
import { parseRecord } from './record'
import { atEdge, type P, sceneOf } from './scene'
import { aimPoint, landingSites, place } from './sites'

const text = (name: string) => readFileSync(`tests/fixtures/${readdirSync('tests/fixtures').find((f) => f.startsWith(name))}`, 'utf8')
const run = (name: string) => parseRecord(text(name))
const moves = (r: ReturnType<typeof run>) => events(r).filter((e) => e.label === 'New Landing Site')

test('Blue Ghost moves its landing site twice, at the heights the scenario says', () => {
  const r = run('blue_ghost')
  const sites = landingSites(r)
  expect(sites.map((s) => Math.round(s.moved))).toEqual([0, 90, 28]) // (-95, -70) to (-20, -20) to (0, 0)
  expect(sites.map((s) => s.at.slice(0, 2).map(Math.round))).toEqual([[-95, -70], [-20, -20], [0, 0]])
  const height = r.telemetry.altitude_m as number[]
  sites.slice(1).forEach((s, i) => { expect(height[s.k]).toBeLessThanOrEqual([400, 220][i]!); expect(height[s.k - 1]).toBeGreaterThan([400, 220][i]!) })
  expect(moves(r).map((e) => [e.row, e.detail])).toEqual([[sites[1]!.k, 'Guidance moved it 90 m'], [sites[2]!.k, 'Guidance moved it 28 m']])
})

test('it heads for each phase\'s own place, and none once it only has to come down', () => {
  const r = run('blue_ghost')
  const phase = r.telemetry.phase as number[]
  expect(aimPoint(r, 0)).toBeUndefined() // No order has been given yet.
  const at = (n: number) => aimPoint(r, phase.findLastIndex((p) => p === n))
  expect(at(0)!.map(Math.round)).toEqual([-1702, -70, 2249]) // 1700 m along the ground, seen from the site's flat axes.
  expect(at(1)!.map(Math.round)).toEqual([-95, -70, 500])
  expect(at(2)![2]).toBeCloseTo(9.8)
  expect(at(3)).toBeUndefined()
  // The flight's own ground track, put through the same sum, is the recorded path.
  const path = r.telemetry.position_m as number[][]
  for (const k of [0, 40, r.time.length - 1]) {
    const [e, n] = (r.telemetry.map_m as number[][])[k]!
    const [height] = [Math.hypot(path[k]![0]!, path[k]![1]!, path[k]![2]! + r.scenario.place.radius_m) - r.scenario.place.radius_m]
    place(e!, n!, height, r.scenario.place.radius_m).forEach((v, i) => expect(v).toBeCloseTo(path[k]![i]!, 2))
  }
})

test('a new plan is a new landing site only if it ends somewhere else', () => {
  expect(landingSites(run('mars_descent_replanned'))).toHaveLength(1)
  expect(moves(run('mars_descent_replanned'))).toEqual([])
  expect(sceneOf(run('mars_descent_replanned'))!.sites).toBeUndefined()
  // Talaria refuses a plan that does not end at the target, so this one is made up.
  const d = JSON.parse(text('mars_descent_replanned'))
  for (const p of d.plans.slice(4)) p.position_m = p.position_m.map((q: number[]) => [q[0]! + 30, q[1], q[2]])
  const r = parseRecord(JSON.stringify(d))
  expect(moves(r).map((e) => e.detail)).toEqual(['Guidance moved it 30 m'])
  expect(sceneOf(r)!.sites).toHaveLength(2)
})

test('the docking corridor is where the chaser steers by, and it waits while outside', () => {
  const r = run('docking-')
  const { corridor: c, craft } = sceneOf(r)!
  expect(c).toMatchObject({ from: [-4.3, 0.04, 0.03], radius: 0.05, slope: 0.1 })
  const plain = JSON.stringify
  expect(plain(drawingOf(r)!.corridor)).toBe(plain(c))
  const { chaser, mechanism } = r.scenario
  const inside = (k: number) => {
    const face = new Vector3(chaser.port_m + mechanism.travel_m, 0, 0).applyQuaternion(craft[0]!.turn(k)).add(new Vector3(...craft[0]!.path[k]!))
    const at = face.sub(new Vector3(...craft[1]!.path[k]!)).applyQuaternion(craft[1]!.turn(k).clone().invert()).sub(new Vector3(...(c!.from as P)))
    return Math.hypot(at.y, at.z) < c!.radius - c!.slope * at.x
  }
  const range = r.telemetry.range_m as number[]
  const enters = r.time.findIndex((_, k) => inside(k))
  expect(inside(0)).toBe(false)
  expect(range[0]! - range[enters]!).toBeLessThan(0.05) // It has not come closer yet.
  const met = r.time.findIndex((t) => t >= r.results.contact_time_s!)
  for (let k = enters + 1; k < met; k++) expect(inside(k)).toBe(true)
})

test('a run from before corridors were recorded has none drawn', () => {
  const d = JSON.parse(text('docking-'))
  delete d.scenario.control.corridor
  expect(sceneOf(parseRecord(JSON.stringify(d)))!.corridor).toBeUndefined()
})

test('a changed site out of the picture is held at its edge, on the side it is on', () => {
  const size = { width: 600, height: 760 }
  expect(atEdge([300, 700], false, size)).toBeUndefined()
  expect(atEdge([300, 2000], false, size)).toEqual({ at: [300, 736], turn: Math.PI / 2 })
  expect(atEdge([900, 380], false, size)).toEqual({ at: [465, 380], turn: 0 })
  expect(atEdge([300, -500], true, size)!.at).toEqual([300, 736]) // Behind the camera, up is down.
  expect(atEdge([0, 3000], false, size)!.at[0]).toBeGreaterThanOrEqual(264) // Clear of the legend.
})
