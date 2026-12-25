/** The problems besides landing, on real records with most rows left out (tests/thin.py). */
import { readFileSync } from 'node:fs'
import { Vector3 } from 'three'
import { describe, expect, it, vi } from 'vitest'
import { events } from './events'
import { endTime, parseRecord } from './record'
import { sceneOf } from './scene'
import { signals, stateOf, valueAt } from './signals'

vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {} })
const { AUTO, speedFor } = await import('./store')

const raw = (f: string) => JSON.parse(readFileSync(`tests/fixtures/${f}.json`, 'utf8'))
const FILES = { docked: 'docking-ed9f59ff', fast: 'docking_too_fast-b72adb6f', landed: 'mars_touchdown-f50eb276', tipped: 'mars_touchdown_tips_over-61dee245', attitude: 'szmuk2018_out_of_plane-ba701c5e', orbit: 'carter1991_case3-0c2a5aa0', moon: 'blue_ghost_m1-448c0743' }
const open = (f: keyof typeof FILES) => { const d = raw(FILES[f]); const r = parseRecord(JSON.stringify(d)); return { d, r, scene: sceneOf(r)!, by: (key: string) => signals(r).find((s) => s.key === key)! } }
const world = (f: keyof typeof FILES, craft: number, k: number, body: [number, number, number]) => { const c = open(f).scene.craft[craft]!; return new Vector3(...body).applyQuaternion(c.turn(k)).add(new Vector3(...c.path[k]!)) }

describe('every problem', () => {
  it('keeps the verdict the library gave', () => {
    const got = Object.fromEntries(Object.keys(FILES).map((f) => { const { verdict } = open(f as 'docked').r; return [f, [verdict.passed, verdict.reason]] }))
    expect(got).toEqual({ docked: [true, 'docked'], fast: [false, 'not captured'], landed: [true, 'landed'], tipped: [false, 'tipped over'], attitude: [true, 'target reached'], orbit: [true, 'target reached'], moon: [true, 'landed'] })
  })
  it('names every signal, draws a scene, and starts with a readable number of plots', () => {
    for (const f of Object.keys(FILES)) {
      const { r, scene } = open(f as 'docked')
      expect(scene.craft[0]!.path).toHaveLength(r.time.length)
      for (const s of signals(r)) expect(s.label, s.key).not.toBe(s.key)
      const shown = signals(r).filter((s) => s.shown).length
      expect(shown).toBeGreaterThanOrEqual(4)
      expect(shown).toBeLessThanOrEqual(6)
    }
  })
  it('refuses a record that does not say what it is, and still reads one it has no picture for', () => {
    const d = raw(FILES.docked)
    expect(() => parseRecord(JSON.stringify({ ...d, problem: undefined }))).toThrow(/what problem/)
    const r = parseRecord(JSON.stringify({ ...d, problem: 'ascent' }))
    expect(sceneOf(r)).toBeUndefined()
    expect(signals(r).length).toBeGreaterThan(10)
  })
})

describe('size', () => {
  it('is the recorded one, and nothing in the legend has to excuse it', () => {
    for (const f of ['docked', 'fast'] as const) {
      const { scene, d } = open(f)
      expect(scene.craft.map((c) => c.shape)).toMatchObject([d.scenario.chaser, d.scenario.target].map((c) => ({ kind: 'port', radius: c.visual.body_radius_m, half: c.visual.body_length_m / 2 })))
      expect(scene.craft.every((c) => !c.tag)).toBe(true)
    }
    const { scene, d } = open('attitude')
    expect(scene.craft[0]).toMatchObject({ shape: { kind: 'lander', radius: d.scenario.lander.visual.body_radius_m, height: d.scenario.lander.visual.body_height_m }, tall: d.scenario.lander.visual.body_height_m })
    expect(scene.craft[0]!.tag).toBeUndefined()
  })
  it('is never guessed: a record without one gets a dot and says so', () => {
    const without = (f: keyof typeof FILES, drop: (s: any) => void) => { const d = raw(FILES[f]); drop(d.scenario); return sceneOf(parseRecord(JSON.stringify(d)))!.craft }
    const seen = [...without('docked', (s) => { delete s.chaser.visual; delete s.target.visual }), ...without('attitude', (s) => { delete s.lander.visual })]
    expect(seen.map((c) => [c.label, c.shape.kind, c.tag])).toEqual([['Chaser', 'point', 'Size Not Recorded'], ['Target', 'point', 'Size Not Recorded'], ['Lander', 'point', 'Size Not Recorded']])
  })
})

describe('touchdown', () => {
  it('puts all four soles on the sloping ground at rest', () => {
    const { r, d } = open('landed')
    const k = r.time.length - 1
    const { legs, centre_of_mass_height_m: h } = d.scenario.lander
    const slope = (d.scenario.ground.slope_deg * Math.PI) / 180
    for (let i = 0; i < 4; i++) {
      const foot = world('landed', 0, k, [legs.footprint_radius_m * Math.cos((i * Math.PI) / 2), legs.footprint_radius_m * Math.sin((i * Math.PI) / 2), legs.foot_radius_m - h + d.telemetry.stroke_m[k][i]])
      expect(foot.x * Math.sin(slope) + foot.z * Math.cos(slope) - legs.foot_radius_m).toBeCloseTo(0, 2)
    }
  })
  it('calculates the tilt the library reports, from the recorded attitude', () => {
    for (const f of ['landed', 'tipped'] as const) {
      const { by, d } = open(f)
      expect(by('tilt').values[0]!.at(-1)).toBeCloseTo(d.results.rest_tilt_deg, 6)
      expect(by('tilt').derived).toBeTruthy()
    }
  })
  it('knows contact from the recorded force, and marks when it began', () => {
    const { scene, r, d } = open('landed')
    expect([scene.craft[0]!.touching!(0), scene.craft[0]!.touching!(r.time.length - 1)]).toEqual([false, true])
    const e = events(r).find((x) => x.label === 'First Contact')!
    expect(e.time).toBeGreaterThanOrEqual(d.results.contact_time_s)
    expect(e.time - d.results.contact_time_s).toBeLessThan(0.02)
  })
  it('has no guidance, and ends when the record does', () => {
    const { r } = open('landed')
    expect(r.guidance).toBeUndefined()
    expect(endTime(r)).toBe(r.time.at(-1))
  })
})

describe('docking', () => {
  it("draws the ring's face where the recorded range says it is from the target's port", () => {
    const { r, d } = open('docked')
    const { chaser, target, mechanism } = d.scenario
    for (const k of [0, 40, r.time.length - 1]) {
      const face = world('docked', 0, k, [chaser.port_m + mechanism.travel_m - d.telemetry.stroke_m[k], 0, 0])
      const c = open('docked').scene.craft[1]!
      const gap = new Vector3(-target.port_m, 0, 0).applyQuaternion(c.turn(k)).add(new Vector3(...c.path[k]!)).sub(face).applyQuaternion(c.turn(k).invert())
      expect(gap.x).toBeCloseTo(d.telemetry.range_m[k], 9)
      expect(Math.hypot(gap.y, gap.z)).toBeCloseTo(d.telemetry.lateral_m[k], 9)
    }
  })
  it('has no ground, and marks contact and the latch only where there was one', () => {
    expect(open('docked').scene.ground).toBeUndefined()
    expect(events(open('docked').r).map((e) => e.label)).toEqual(['Docked', 'First Contact', 'Latched'])
    expect(events(open('fast').r).map((e) => e.label)).toEqual(['Not Captured', 'First Contact'])
  })
  it('says that the contact force includes the latch, and shows it fall away once docked', () => {
    const force = open('docked').by('contact_force_n')
    expect(force.note).toMatch(/latch/)
    expect(Math.hypot(...force.values.map((v) => v.at(-1)!))).toBeLessThan(1)
    expect(open('landed').by('contact_force_n').note).toBeUndefined()
  })
  it("gives a craft its own state, without the other's", () => {
    const labels = stateOf(signals(open('docked').r), 'chaser').map((s) => s.label)
    expect(labels).toContain('Chaser Position')
    expect(labels).toContain('Range')
    expect(labels.some((l) => l.startsWith('Target') || l.includes('Momentum'))).toBe(false)
  })
})

describe('landing with attitude', () => {
  it('sends the exhaust opposite to the thrust that pushes the lander', () => {
    const { r, d, scene } = open('attitude')
    const k = 20
    const { dir, share } = scene.craft[0]!.push!(k)!
    const [a, b] = [d.telemetry.velocity_m_s[k], d.telemetry.velocity_m_s[k + 1]]
    const dt = r.time[k + 1]! - r.time[k]!
    const pushed = new Vector3(...[0, 1, 2].map((i) => (b[i] - a[i]) / dt - d.scenario.truth.gravity_m_s2[i]) as [number, number, number]).normalize()
    expect(new Vector3(...dir).applyQuaternion(scene.craft[0]!.turn(k)).dot(pushed)).toBeLessThan(-0.99)
    expect(share).toBeCloseTo(Math.hypot(...d.telemetry.thrust_n[k]) / d.scenario.lander.engine.max_thrust_n, 12)
    expect(scene.craft[0]!.push!(r.time.length - 1)).toBeUndefined()
  })
  it('agrees with the largest tilt, stays inside its limits, and keeps the plan to its own points', () => {
    const { by, d, scene } = open('attitude')
    expect(Math.max(...by('tilt').values[0]!)).toBeCloseTo(d.results.largest_tilt_deg, 1)
    expect(Math.max(...by('gimbal').values[0]!.slice(0, -1))).toBeLessThanOrEqual(d.scenario.lander.engine.max_gimbal_deg + 0.01)
    expect(scene.planDots).toHaveLength(d.guidance.reference.time_s.length)
    expect(by('position_m').planned!.values[0]).toEqual(d.guidance.reference.position_m.map((p: number[]) => p[0]))
    expect(valueAt(by('thrust'), 0, d.telemetry.time_s.length - 1)).toBeUndefined()
  })
})

describe('rendezvous', () => {
  it('has the planet below, no ground, and an arrow and a mark for each burn', () => {
    const { scene, r, d } = open('orbit')
    expect([scene.up, scene.ground, scene.craft[0]!.shape.kind]).toEqual([-1, undefined, 'point'])
    expect(scene.burns).toHaveLength(d.results.burns)
    expect(events(r).filter((e) => e.label.startsWith('Burn'))).toHaveLength(d.results.burns)
    expect(signals(r).find((s) => s.key === 'position_m')!.parts).toEqual(['x', 'y', 'z'])
  })
  it('plays an orbit within a minute, and leaves the chosen speed alone between like runs', () => {
    const [orbit, short] = [open('orbit').r, open('landed').r]
    expect(speedFor(undefined, orbit, 1)).toBe(100)
    expect(speedFor(orbit, orbit, 30)).toBe(30)
    expect([speedFor(short, short, 5), speedFor(orbit, short, 100)]).toEqual([5, 1])
  })
})

describe('landing on the Moon', () => {
  it('moves every part from the record, and gives the lander no ground where the images are not', () => {
    const { d, scene } = open('moon')
    expect(scene.craft[0]!.shape).toMatchObject({ kind: 'model', soles: d.scenario.lander.centre_of_mass_height_m, stroke: d.telemetry.stroke_m, padTilt: d.telemetry.pad_tilt_deg, rcs: d.telemetry.rcs_share, main: d.telemetry.main_share })
    expect(scene.site).toMatchObject({ name: 'blue_ghost_m1', radius: d.scenario.place.radius_m })
    d.scenario.place.latitude_deg = 0
    expect(sceneOf(parseRecord(JSON.stringify(d)))!.site).toBeUndefined()
  })
  it('stands on the ground when it has landed, the crushed legs leaving it lower', () => {
    const { d, r } = open('moon')
    const soles = world('moon', 0, r.time.length - 1, [0, 0, -d.scenario.lander.centre_of_mass_height_m])
    expect(soles.length()).toBeLessThan(0.1)
    expect(Math.min(...d.telemetry.stroke_m.at(-1))).toBeGreaterThan(0.001)
  })
  it('shows leg crush in millimetres, as it is a few of them', () => {
    const { d, by } = open('moon')
    const crush = by('stroke_m')
    expect(crush.unit).toBe('mm')
    expect(valueAt(crush, 0, d.telemetry.stroke_m.length - 1)).toBeCloseTo(d.telemetry.stroke_m.at(-1)[0] * 1000, 9)
  })
  it('marks each phase the record gives a start to', () => {
    expect(events(open('moon').r).map((e) => e.label)).toEqual(expect.arrayContaining(['Pitch Over', 'Terminal Guidance', 'Landing', 'First Contact']))
  })
  it('plays by rows where a long run has parts recorded finely, and by the clock otherwise', () => {
    const { r } = open('moon')
    const time = [...Array.from({ length: 2400 }, (_, i) => i / 4), ...Array.from({ length: 2000 }, (_, i) => 600 + i / 100)]
    expect(speedFor(undefined, { ...r, time }, 1)).toBe(AUTO)
    expect(speedFor(undefined, { ...r, time: time.slice(0, 2400) }, 1)).toBe(10)
  })
})

it('a plan changed in flight is drawn from where it began, and the row says which is flown', () => {
  const r = parseRecord(readFileSync('tests/fixtures/mars_descent_replanned-polynomial-dedec991.json', 'utf8'))
  const { plans, plan, craft } = sceneOf(r)!
  expect(plan).toEqual([])
  expect(plans!.paths).toHaveLength(11)
  const [first, last] = [plans!.at(0), plans!.at(r.time.length - 1)]
  expect([first, last]).toEqual([0, 10])
  // Each begins on the path flown, and the first did not know where that would be.
  const off = (p: number[], q: number[]) => Math.hypot(...p.map((v, i) => v - q[i]!))
  const far = (p: number[]) => Math.min(...craft[0]!.path.map((q) => off(p, q)))
  for (const path of plans!.paths) { expect(far(path[0]!)).toBeLessThan(25); expect(off(path.at(-1)!, [0, 0, 0])).toBeLessThan(0.01) }
  const [k, t] = [Math.round(r.time.length * 0.7), r.time[Math.round(r.time.length * 0.7)]!]
  expect(off(craft[0]!.path[k]!, plans!.paths[0]![Math.round((t / 42.5) * 100)]!)).toBeGreaterThan(15)
})
