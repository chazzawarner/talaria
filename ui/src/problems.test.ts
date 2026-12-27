/** The problems besides landing, on real records with most rows left out (tests/thin.py). */
import { readFileSync } from 'node:fs'
import { Vector3 } from 'three'
import { describe, expect, it, vi } from 'vitest'
import { events } from './events'
import { endTime, parseRecord } from './record'
import { folded, fromDown, type Model, sceneOf, swivelled } from './scene'
import { partColor, signals, split, stateOf, valueAt } from './signals'

vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {} })
const { AUTO, speedFor } = await import('./store')

const raw = (f: string) => JSON.parse(readFileSync(`tests/fixtures/${f}.json`, 'utf8'))
const FILES = { docked: 'docking-ed9f59ff', fast: 'docking_too_fast-b72adb6f', landed: 'mars_touchdown-f50eb276', tipped: 'mars_touchdown_tips_over-61dee245', attitude: 'szmuk2018_out_of_plane-ba701c5e', orbit: 'carter1991_case3-0c2a5aa0', moon: 'blue_ghost_m1-448c0743', dragon: 'crew_dragon_demo2-76cdcc81', missed: 'crew_dragon_off_centre-0cd1371c', ship: 'starship_flight15-1dc758c1', lost: 'starship_engine_out-fa13879c', filled: 'starship_refuelling-be68752c', gassy: 'starship_refuelling_unsettled-028d9558', lunar: 'artemis_iii_docking-bde15bee', untold: 'artemis_iii_orion_not_told-fca21f8b', caught: 'clearspace_1_proba_1-9f8aee47', jammed: 'clearspace_1_too_fast-ceb6e611', rover: 'perseverance-97046214', dropped: 'perseverance_let_go_too_soon-4982b160' }
const open = (f: keyof typeof FILES) => { const d = raw(FILES[f]); const r = parseRecord(JSON.stringify(d)); return { d, r, scene: sceneOf(r)!, by: (key: string) => signals(r).find((s) => s.key === key)! } }
const world = (f: keyof typeof FILES, craft: number, k: number, body: [number, number, number]) => { const c = open(f).scene.craft[craft]!; return new Vector3(...body).applyQuaternion(c.turn(k)).add(new Vector3(...c.path[k]!)) }

describe('every problem', () => {
  it('keeps the verdict the library gave', () => {
    const got = Object.fromEntries(Object.keys(FILES).map((f) => { const { verdict } = open(f as 'docked').r; return [f, [verdict.passed, verdict.reason]] }))
    expect(got).toEqual({ docked: [true, 'docked'], fast: [false, 'not captured'], landed: [true, 'landed'], tipped: [false, 'tipped over'], attitude: [true, 'target reached'], orbit: [true, 'target reached'], moon: [true, 'landed'], dragon: [true, 'docked'], missed: [false, 'not captured'], ship: [true, 'caught'], lost: [false, 'missed the arms'], filled: [true, 'refuelled'], gassy: [false, 'drew gas'], lunar: [true, 'docked'], untold: [false, 'lost attitude'], caught: [true, 'captured'], jammed: [false, 'held askew'], rover: [true, 'landed'], dropped: [false, 'dropped the rover'] })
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
    const dragon = signals(open('dragon').r)
    expect(dragon.some((s) => s.label === 'Target Torque')).toBe(true)
    expect(stateOf(dragon, 'chaser').some((s) => s.label.startsWith('Target'))).toBe(false)
    expect(stateOf(dragon, 'target').some((s) => s.label === 'Target Torque')).toBe(true)
  })
  it('never leaves one part of a signal on a row of its own, where nothing would name it', () => {
    const like = open('docked').by('position_m')
    for (let n = 1; n <= 17; n++) {
      const parts = Array.from({ length: n }, (_, i) => String(i + 1))
      const rows = split({ ...like, parts, values: parts.map((p) => [Number(p)]) })
      expect(rows.flatMap((s) => s.parts)).toEqual(parts)
      expect(rows.flatMap((s) => s.values.map((v) => String(v[0])))).toEqual(parts)
      // Each part keeps the colour it has in the plot of them all.
      const whole = { ...like, parts }
      expect(rows.flatMap((s) => s.parts.map((_, i) => partColor(s, i)))).toEqual(parts.map((_, i) => partColor(whole, i)))
      for (const s of rows) expect(s.parts.length).toBeLessThanOrEqual(4)
      if (n > 1) for (const s of rows) expect(s.parts.length).toBeGreaterThan(1)
    }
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

describe('docking in orbit', () => {
  const dragon = () => { const o = open('dragon'); return { ...o, last: o.r.time.length - 1, first: o.d.telemetry.latched.findIndex(Boolean) as number } }
  it('draws both craft from their models, over the Earth, with up away from it', () => {
    const { scene, r, d } = dragon()
    expect(scene.craft.map((c) => [c.label, c.tag, (c.shape as { model?: string }).model])).toEqual([['Crew Dragon', undefined, 'crew_dragon'], ['Space Station', undefined, 'iss']])
    expect(scene.craft[0]!.shape).toMatchObject({ firing: r.telemetry.thruster_share, ring: r.telemetry.ring_m, tilt: r.telemetry.ring_tilt_deg, jets: d.scenario.chaser.thrusters.layout })
    expect([scene.up, scene.site?.name]).toEqual([-1, 'earth_orbit'])
  })
  it('puts the docking planes where the recorded range says they are', () => {
    const { r, d, last, first } = dragon()
    const { chaser, target } = d.scenario
    for (const k of [0, 60, first, last]) {
      const gap = world('dragon', 0, k, [chaser.port_m, 0, 0]).sub(world('dragon', 1, k, target.port_m))
      expect(gap.length()).toBeCloseTo(d.telemetry.range_m[k], 4)
    }
    expect(world('dragon', 0, r.time.length - 1, [chaser.port_m, 0, 0]).distanceTo(world('dragon', 1, last, target.port_m))).toBeLessThan(0.01)
  })
  it("has the ring's face on the port at contact, and drawn in once docked", () => {
    const { d, last, first } = dragon()
    const port = d.scenario.target.port_m
    const face = (k: number) => { const [x, y, z] = d.telemetry.ring_m[k]; return world('dragon', 0, k, [x + 0.05, y, z]) }
    expect(face(first).distanceTo(world('dragon', 1, first, port))).toBeLessThan(0.02)
    expect(d.telemetry.ring_m[last][0] + 0.05).toBeCloseTo(d.scenario.chaser.port_m, 2)
  })
  it('pushes the way the exhaust does not go', () => {
    const { scene, d } = dragon()
    const s = scene.craft[0]!.shape as { jets: { exhaust: number[] }[]; firing: number[][] }
    // The first burn of the transfer: thrust adds up to the way the craft then speeds up.
    const k = s.firing.findIndex((f) => Math.max(...f) > 0.7)
    const push = s.jets.reduce((sum, j, i) => sum.addScaledVector(new Vector3(...(j.exhaust as [number, number, number])), -s.firing[k]![i]!), new Vector3()).applyQuaternion(scene.craft[0]!.turn(k))
    const [a, b] = [d.telemetry.chaser_velocity_m_s[k - 1], d.telemetry.chaser_velocity_m_s[k + 1]]
    expect(push.normalize().dot(new Vector3(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalize())).toBeGreaterThan(0.95)
  })
  it('marks its phases, contact, latch and hooks, and only those that happened', () => {
    expect(events(open('dragon').r).map((e) => e.label)).toEqual(expect.arrayContaining(['Docked', 'First Contact', 'Latched', 'Hooks Closed', 'Transfer', 'Final Approach']))
    const missed = events(open('missed').r).map((e) => e.label)
    expect(missed).toContain('First Contact')
    expect(missed).not.toContain('Latched')
    expect(missed).not.toContain('Hooks Closed')
  })
  it('slows down where it was recorded more finely', () => {
    expect(speedFor(undefined, open('dragon').r, 1)).not.toBe(1)
  })
})

describe('a catch by a tower', () => {
  const ship = () => { const o = open('ship'); return { ...o, shape: o.scene.craft[0]!.shape as Model<'starship'>, last: o.r.time.length - 1 } }
  it('draws the ship from its model at Starbase, every moving part from the record', () => {
    const { scene, d, r, shape } = ship()
    expect(shape).toMatchObject({ model: 'starship', folds: d.telemetry.flap_deg, swivel: d.telemetry.gimbal_deg, throttle: d.telemetry.throttle })
    expect(scene.site).toMatchObject({ name: 'starbase', bearing: 153, rail: 129, along: 24, give: r.telemetry.arm_travel_m })
    delete d.scenario.ship.visual
    expect(sceneOf(parseRecord(JSON.stringify(d)))!.craft[0]!.tag).toBe('Size Not Recorded')
  })
  it('has the pins where the record puts them from the catch, and on the pushed-down pads at rest', () => {
    const { d, last } = ship()
    const { ship: body, tower } = d.scenario
    const way = (tower.bearing_deg * Math.PI) / 180
    const [along, across] = [new Vector3(Math.sin(way), Math.cos(way), 0), new Vector3(-Math.cos(way), Math.sin(way), 0)]
    const out = (body.pins.inner_m + body.pins.outer_m) / 2
    for (const k of [0, 60, last]) [1, -1].forEach((side, i) => {
      const pin = world('ship', 0, k, [0, side * out, body.pins.height_m - body.centre_of_mass_m])
      const drawn = [pin.dot(along) - tower.catch_m, pin.dot(across), pin.z - tower.rail_height_m]
      drawn.forEach((v, j) => expect(v).toBeCloseTo(d.telemetry.pins_m[k][3 * i + j], 4))
      if (k === last) expect(drawn[2]).toBeCloseTo(-d.telemetry.arm_travel_m[k][i], 2)
    })
  })
  it('folds all four flaps away from the belly, the same on both sides', () => {
    const { d, shape } = ship()
    const { forward, aft } = d.scenario.ship.shape
    const tips = [[forward, 1], [forward, -1], [aft, 1], [aft, -1]].map(([flap, side], i) => new Vector3(flap.reach[0], side * flap.reach[1], flap.reach[2]).applyQuaternion(folded(shape.hinges[i]!, 80)))
    expect(Math.max(...tips.map((t) => t.x))).toBeLessThan(-0.8)
    for (const i of [0, 2]) expect(tips[i]!.distanceTo(tips[i + 1]!.clone().multiply(new Vector3(1, -1, 1)))).toBeLessThan(1e-9)
  })
  it('points the engines so that, with the air, they give the acceleration the velocities show', () => {
    const { r, d, scene, shape } = ship()
    const k = r.time.findIndex((t) => t > 24)
    const { thrust_n: most } = d.scenario.ship.engines
    const push = new Vector3(...(d.telemetry.air_force_n[k] as [number, number, number]))
    shape.throttle[k]!.forEach((share, i) => push.addScaledVector(new Vector3(0, 0, 1).applyQuaternion(swivelled(shape.swivel[k], i)), share * most))
    push.applyQuaternion(scene.craft[0]!.turn(k)).divideScalar(d.telemetry.mass_kg[k])
    const [a, b] = [d.telemetry.velocity_m_s[k - 1], d.telemetry.velocity_m_s[k + 1]]
    const dt = r.time[k + 1]! - r.time[k - 1]!
    const felt = new Vector3((b[0] - a[0]) / dt, (b[1] - a[1]) / dt, (b[2] - a[2]) / dt + d.scenario.gravity_m_s2)
    expect(push.distanceTo(felt)).toBeLessThan(0.03 * felt.length())
  })
  it('marks the flip, each engine phase and the first touch, and no touch where it missed', () => {
    expect(events(open('ship').r).map((e) => e.label)).toEqual(expect.arrayContaining(['Caught', 'Flip', 'Three Engines', 'Two Engines', 'Capture', 'First Contact']))
    expect(events(open('lost').r).map((e) => e.label)).not.toContain('First Contact')
  })
})

describe('refuelling in orbit', () => {
  type Ship = Model<'starship_in_orbit'>
  const filled = (f: 'filled' | 'gassy' = 'filled') => { const o = open(f); return { ...o, ships: o.scene.craft.map((c) => c.shape as Ship), last: o.r.time.length - 1, first: o.d.telemetry.latched.findIndex(Boolean) as number } }
  const pushed = (s: Ship, k: number) => s.jets.reduce((sum, j, i) => sum.addScaledVector(new Vector3(...j.exhaust), -s.firing[k]![i]!), new Vector3())
  it('draws two Starships over the Earth, one with probes, and says that none has done this', () => {
    const { scene, ships, d } = filled()
    expect(scene.craft.map((c) => [c.label, c.tag])).toEqual([['Tanker', 'Planned, Not Flown'], ['Starship', undefined]])
    expect(scene.craft[0]!.tagNote).toMatch(/No ship has filled another in orbit yet.*guesses.*chosen/)
    expect(ships.map((s) => !!s.gear)).toEqual([true, false])
    expect(ships.map((s) => s.firing)).toEqual([d.telemetry.chaser_thruster_share, d.telemetry.target_thruster_share])
    expect([scene.up, scene.site?.name]).toEqual([-1, 'earth_orbit'])
    delete d.scenario.ship.visual
    const plain = sceneOf(parseRecord(JSON.stringify(d)))!
    expect(plain.craft.map((c) => c.tag)).toEqual(['Size Not Recorded', 'Size Not Recorded'])
    expect([plain.liquidNote, plain.latchNote]).toEqual([undefined, undefined])
  })
  it('puts the ships back to back, noses the same way, as far apart as the recorded range', () => {
    for (const f of ['filled', 'gassy'] as const) {
      const { d, scene, last, first } = filled(f)
      const { port_m: port } = d.scenario.ship
      for (const k of [0, 40, first, last]) {
        const tip = world(f, 0, k, d.telemetry.probes_m[k])
        const target = scene.craft[1]!
        const seen = tip.sub(new Vector3(...target.path[k]!)).applyQuaternion(target.turn(k).invert())
        expect(seen.x - port).toBeCloseTo(d.telemetry.range_m[k], 2)
        const [out, nose] = [new Vector3(1, 0, 0), new Vector3(0, 0, 1)].map((v) => v.clone().applyQuaternion(scene.craft[0]!.turn(k)).dot(v.clone().applyQuaternion(target.turn(k))))
        expect(out).toBeLessThan(-0.9999)
        expect(nose).toBeGreaterThan(0.9999)
      }
    }
  })
  it('shows as much liquid as there is, over the outlet while it is pushed there, and moving from one ship to the other', () => {
    const { ships, d, r, last } = filled()
    const k = r.time.findIndex((t) => t >= 1800)
    const deep = (s: Ship, k: number) => s.tanks.map((t, i) => s.kg[k]![i]! / t.kgPerM)
    for (const s of ships) deep(s, k).forEach((h, i) => expect(s.middle[k]![i]! - h / 2).toBeCloseTo(s.tanks[i]!.bottom, 2))
    // By hand: 1,141 kg/m3 in a tank 9 m across is 72.6 t for each metre.
    expect(ships[0]!.tanks[0]!.kgPerM).toBeCloseTo(72588, -1)
    const moved = ships.map((s) => s.kg[last]![0]! + s.kg[last]![1]! - s.kg[0]![0]! - s.kg[0]![1]!)
    expect(-moved[0]! - moved[1]!).toBeCloseTo(d.results.propellant_used_kg, 1)
    expect(moved[1]).toBeGreaterThan(90_000)
    // A line is drawn only while something flows, which is only while locked.
    ships[0]!.flow.forEach((f, k) => { if (Math.max(...f) > 0) expect(ships[0]!.gear!.locked[k]).toBe(1) })
    expect(ships[0]!.flow.some((f) => f[0]! > 0)).toBe(true)
  })
  it('pushes the way the exhaust does not go: towards the other ship first, and nose first to settle', () => {
    const { ships, scene, d, r } = filled()
    const k = ships[0]!.firing.findIndex((f) => Math.max(...f) > 0.05)
    const [a, b] = [d.telemetry.chaser_velocity_m_s[k - 1], d.telemetry.chaser_velocity_m_s[k + 1]]
    expect(pushed(ships[0]!, k).applyQuaternion(scene.craft[0]!.turn(k)).normalize().dot(new Vector3(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalize())).toBeGreaterThan(0.9)
    const settling = r.time.findIndex((t) => t > d.results.settling_starts_s + 60)
    for (const s of ships) expect(pushed(s, settling).normalize().z).toBeGreaterThan(0.95)
  })
  it('marks each stage, contact, the latch and the lock', () => {
    for (const f of ['filled', 'gassy'] as const) expect(events(open(f).r).map((e) => e.label)).toEqual(expect.arrayContaining([f === 'filled' ? 'Refuelled' : 'Drew Gas', 'First Contact', 'Latched', 'Locked', 'Settling', 'Transferring', 'Finishing']))
  })
})

describe('Orion docking with Starship', () => {
  type Shapes = [Model<'orion'>, Model<'starship_with_port'>]
  const met = (f: 'lunar' | 'untold' = 'lunar') => { const o = open(f); return { ...o, shapes: o.scene.craft.map((c) => c.shape) as Shapes, last: o.r.time.length - 1, first: o.d.telemetry.latched.findIndex(Boolean) as number } }
  it('draws both from their models and their own thrusters, and says that nobody has flown it', () => {
    const { scene, shapes, d } = met()
    expect(scene.craft.map((c) => [c.label, c.tag])).toEqual([['Orion', 'Planned, Not Flown'], ['Starship', 'Port Invented']])
    expect(scene.craft[0]!.tagNote).toMatch(/planned for 2027.*chosen/)
    expect(scene.craft[1]!.tagNote).toMatch(/guesses/)
    expect(shapes.map((s) => s.model)).toEqual(['orion', 'starship_with_port'])
    expect(shapes.map((s) => s.firing)).toEqual([d.telemetry.thruster_share, d.telemetry.target_thruster_share])
    expect(shapes.map((s) => s.jets)).toEqual([d.scenario.chaser.thrusters.layout, d.scenario.target.thrusters.layout])
    delete d.scenario.chaser.visual
    delete d.scenario.target.visual
    expect(sceneOf(parseRecord(JSON.stringify(d)))!.craft.map((c) => [c.label, c.tag])).toEqual([['Chaser', 'Size Not Recorded'], ['Target', 'Size Not Recorded']])
  })
  it('puts them nose to nose, as far apart as the recorded range, and together at the end', () => {
    const { d, last, first } = met()
    for (const k of [0, 60, first, last]) {
      const [nose, port] = [world('lunar', 0, k, [d.scenario.chaser.port_m, 0, 0]), world('lunar', 1, k, d.scenario.target.port_m)]
      expect(nose.distanceTo(port)).toBeCloseTo(d.telemetry.range_m[k], 4)
    }
    expect(d.telemetry.range_m[last]).toBeLessThan(0.01)
  })
  it('pushes the way neither exhaust goes: Orion towards Starship first, Starship round the turn', () => {
    const { shapes, scene, d, r } = met()
    const push = (s: Shapes[number], k: number) => s.jets.map((j, i) => new Vector3(...j.exhaust).multiplyScalar(-s.firing[k]![i]!))
    const k = r.time.findIndex((t) => t > 62)
    expect(push(shapes[0], k).reduce((a, b) => a.add(b)).applyQuaternion(scene.craft[0]!.turn(k)).normalize().x).toBeLessThan(-0.9)
    // Its torque about its own centre of mass, over the seconds in which the turn of +15 degrees about z begins.
    const [from, to] = [d.results.pair_turning_starts_s, d.results.pair_turning_starts_s + 100]
    let turning = 0
    r.time.forEach((t, k) => { if (t > from && t <= to) push(shapes[1], k).forEach((f, i) => { turning += new Vector3(...shapes[1].jets[i]!.position_m).cross(f).z }) })
    expect(turning).toBeGreaterThan(0)
  })
  it('opens with how far the pair is turned from its order, which only the good run keeps small', () => {
    const [good, bad] = [met(), met('untold')]
    const end = (o: typeof good) => o.by('pair_error_deg').values[0]!.at(-1)!
    expect(end(good)).toBeCloseTo(good.d.results.end_pair_error_deg, 2)
    expect(Math.max(...bad.by('pair_error_deg').values[0]!)).toBeGreaterThan(5)
    expect([good.by('pair_error_deg').shown, open('dragon').by('stroke_m').shown, good.by('stroke_m').shown]).toEqual([true, true, false])
    expect(good.by('pair_error_deg').limits).toEqual([{ label: 'Max', value: 5 }])
  })
  it('marks contact, latch, hooks and each stage of the joined flight', () => {
    for (const f of ['lunar', 'untold'] as const) expect(events(open(f).r).map((e) => e.label)).toEqual(expect.arrayContaining(['First Contact', 'Latched', 'Hooks Closed', 'Pair Resting', 'Pair Turning', 'Pair Steadying']))
  })
})

describe('ClearSpace-1 catching PROBA-1', () => {
  type Shapes = [Model<'clearspace_1'>, Model<'proba_1'>]
  const caught = (f: 'caught' | 'jammed' = 'caught') => { const o = open(f); return { ...o, shapes: o.scene.craft.map((c) => c.shape) as Shapes, last: o.r.time.length - 1 } }
  /** The end of an arm, worked out as the drawing should place it, from the middle of the box along the box's axes. */
  const tip = (f: 'caught' | 'jammed', arm: number, k: number) => {
    const { shapes: [{ arms, bends }, { middle }], scene } = caught(f)
    const a = arms[arm]!
    const first = arms.slice(0, arm).reduce((n, x) => n + x.links.length, 0)
    const at = new Vector3(a.forward, a.outward, 0)
    let bent = 0
    a.links.forEach((long, i) => { bent += (bends[k]![first + i]! * Math.PI) / 180; at.add(new Vector3(Math.cos(bent), Math.sin(bent), 0).multiplyScalar(long)) })
    at.applyAxisAngle(new Vector3(1, 0, 0), (a.around * Math.PI) / 180).applyQuaternion(scene.craft[0]!.turn(k)).add(new Vector3(...scene.craft[0]!.path[k]!))
    return at.applyQuaternion(scene.craft[1]!.turn(k).invert()).sub(new Vector3(...middle))
  }
  it('draws both from their models, and says what is planned and what is invented', () => {
    const { scene, shapes, d } = caught()
    expect(scene.craft.map((c) => [c.label, c.tag])).toEqual([['ClearSpace-1', 'Planned, Not Flown'], ['PROBA-1', 'Tumble Invented']])
    expect(scene.craft[0]!.tagNote).toMatch(/2030.*chosen/)
    expect(scene.craft[1]!.tagNote).toMatch(/not published.*chosen.*guess/)
    expect([scene.up, scene.site?.name]).toEqual([-1, 'earth_orbit'])
    expect(shapes[0].jets).toEqual(d.scenario.chaser.thrusters.layout)
    expect(shapes[0].firing).toEqual(d.telemetry.thruster_share)
    expect(shapes[0].arms.map((a) => [a.name, a.around, a.links.length])).toEqual([['capture', 0, 3], ['capture', 180, 3], ['blocker', 90, 1], ['blocker', 270, 1]])
    delete d.scenario.chaser.visual
    delete d.scenario.target.visual
    expect(sceneOf(parseRecord(JSON.stringify(d)))!.craft.map((c) => [c.label, c.tag])).toEqual([['Chaser', 'Size Not Recorded'], ['Target', 'Size Not Recorded']])
  })
  it("draws the box's near face as far from the deck as the recorded gap, and as far off to the side", () => {
    const { d, shapes, last, scene } = caught()
    const half = d.scenario.target.size_m[0] / 2
    for (const k of [40, Math.floor(last / 2), last]) {
      const middle = world('caught', 1, k, shapes[1].middle).sub(new Vector3(...scene.craft[0]!.path[k]!)).applyQuaternion(scene.craft[0]!.turn(k).invert())
      expect(middle.x - half - d.scenario.chaser.deck_m).toBeCloseTo(d.telemetry.gap_m[k], 5)
      expect(Math.hypot(middle.y, middle.z)).toBeCloseTo(d.telemetry.lateral_m[k], 5)
    }
  })
  it('closes the arms round the box: beside it at first, and both tips behind its far face at the end', () => {
    const { d, last, r } = caught()
    const [x, y] = d.scenario.target.size_m.map((v: number) => v / 2)
    const triggered = r.time.findIndex((t) => t >= d.results.enclosing_starts_s)
    for (const arm of [0, 1]) {
      const [before, after] = [tip('caught', arm, triggered), tip('caught', arm, last)]
      expect(Math.hypot(before.y, before.z)).toBeGreaterThan(y)
      expect(after.x).toBeLessThan(-x)
      expect(after.x).toBeGreaterThan(-x - 0.1)
      expect(Math.hypot(after.y, after.z)).toBeLessThan(y)
    }
    const jammed = caught('jammed')
    expect(Math.max(...[0, 1].map((arm) => tip('jammed', arm, jammed.last).x))).toBeGreaterThan(-x)
  })
  it('marks the cage, the first touch and the hold, and no hold for the one that jams', () => {
    const labels = (f: 'caught' | 'jammed') => events(open(f).r).map((e) => e.label)
    expect(labels('caught')).toEqual(expect.arrayContaining(['Captured', 'Meeting', 'Closing In', 'Enclosing', 'Caged', 'First Contact', 'Gripping', 'Held', 'Stopping', 'Steadying']))
    expect(labels('jammed')).toEqual(expect.arrayContaining(['Held Askew', 'Caged', 'First Contact']))
    expect(labels('jammed')).not.toContain('Held')
    const { d, r } = caught()
    const caged = events(r).find((e) => e.label === 'Caged')!
    expect(caged.time).toBeGreaterThanOrEqual(d.results.caged_s)
    expect(caged.time - d.results.caged_s).toBeLessThan(0.11)
  })
  it('shows the limits that hold throughout', () => {
    const { by, d } = caught()
    expect(['arm_load_n', 'pair_error_deg'].map((k) => by(k).limits)).toEqual([[{ label: 'Max', value: d.scenario.gates.peak_load_n }], [{ label: 'Max', value: d.scenario.gates.pair_attitude_deg }]])
    // These are judged only when the arms start to close, and the target drifts further afterwards.
    expect(['lateral_m', 'lateral_m_s', 'misaligned_deg', 'mismatch_deg_s'].map((k) => by(k).limits)).toEqual([undefined, undefined, undefined, undefined])
    expect(by('arm_deg').parts[3]).toBe('Capture 2 Shoulder')
    expect(by('closing_m_s').limits).toBeUndefined()
  })
})

describe('Perseverance and its sky crane', () => {
  type Shapes = [Model<'sky_crane'>, Model<'perseverance'>]
  const crane = (f: 'rover' | 'dropped' = 'rover') => { const o = open(f); return { ...o, shapes: o.scene.craft.map((c) => c.shape) as Shapes, last: o.r.time.length - 1, cut: o.d.telemetry.bridles_cut.findIndex(Boolean) as number } }
  it('draws both from their models over Jezero, and says what is judged and what is invented', () => {
    const { scene, shapes, d } = crane()
    expect(scene.craft.map((c) => [c.label, c.tag, c.key])).toEqual([['Descent Stage', 'Detail Judged By Eye', 'stage'], ['Perseverance', undefined, 'rover']])
    expect(shapes).toMatchObject([{ model: 'sky_crane', jets: d.scenario.stage.engines.layout, most: 3200, thrust: d.telemetry.thrust_n }, { model: 'perseverance', folded: 35, legs: d.telemetry.leg_deg }])
    expect([scene.site?.name, scene.ground, scene.up]).toEqual(['jezero', undefined, 1])
    const k = d.telemetry.thrust_n.findIndex((row: number[]) => row[1] === 30 && row[0]! > 1000)
    expect((scene.site as { firing: (k: number) => number }).firing(k)).toBeCloseTo(Math.max(...d.telemetry.thrust_n[k]) / 3200, 12)
    delete d.scenario.stage.visual
    delete d.scenario.rover.visual
    expect(sceneOf(parseRecord(JSON.stringify(d)))!.craft.map((c) => [c.label, c.tag])).toEqual([['Descent Stage', 'Size Not Recorded'], ['Rover', 'Size Not Recorded']])
  })
  it('shows a grid that slopes as the scenario says where the images would not fit', () => {
    const { d } = crane()
    d.scenario.ground = { ...d.scenario.ground, slope_deg: 20, downhill_deg: 40 }
    const { site, ground } = sceneOf(parseRecord(JSON.stringify(d)))!
    expect(site).toBeUndefined()
    // As the grid is turned: its first axis points down the slope, towards 40 degrees from north.
    const down = new Vector3(1, 0, 0).applyAxisAngle(new Vector3(0, 1, 0), ground!.slope).applyAxisAngle(new Vector3(0, 0, 1), ground!.downhill!)
    const [slope, way] = [20, 40].map((v) => (v * Math.PI) / 180) as [number, number]
    expect(down.toArray().map((v) => v.toFixed(9))).toEqual([Math.cos(slope) * Math.sin(way), Math.cos(slope) * Math.cos(way), -Math.sin(slope)].map((v) => v.toFixed(9)))
  })
  it('draws the bridles as long as they were paid out while they pull, and none once cut', () => {
    const { d, shapes: [stage], cut, last } = crane()
    let compared = 0
    for (let k = 0; k < cut; k++) stage.bridles(k).forEach((end, i) => {
      if (d.telemetry.bridle_pull_n[k][i] < 100) return
      // A pull of 6 kN stretches 8 m of bridle by 5 cm.
      expect(Math.abs(Math.hypot(...end) - d.telemetry.bridle_out_m[k][i])).toBeLessThan(0.05)
      compared++
    })
    expect(compared).toBeGreaterThan(200)
    expect(cut).toBeGreaterThan(0)
    expect([stage.bridles(cut), stage.bridles(last)]).toEqual([[], []])
  })
  it('stands the wheels on the ground at rest, and lifts them all when folded', () => {
    const { d, last } = crane()
    const { legs: g, body_height_m: high, legs: { stowed_deg } } = d.scenario.rover
    const [Y, slope, way] = [new Vector3(0, 1, 0), (1.2 * Math.PI) / 180, (40 * Math.PI) / 180]
    const up = new Vector3(Math.sin(slope) * Math.sin(way), Math.sin(slope) * Math.cos(way), Math.cos(slope))
    /** The hubs as the model's joints carry them, from the rover's recorded point. */
    const hubs = (row: number[] | undefined) => ([1, -1] as const).flatMap((side, i) => {
      const [rocker, front, rear, bogie] = fromDown(row, stowed_deg).slice(4 * i).map((p) => p.turn) as [number, number, number, number]
      const y = side * g.wheels_out_m
      const [pivot, hinge] = [g.pivot_m, g.bogie_m].map(([x, z]: number[]) => new Vector3(x, y, z! - high)) as [Vector3, Vector3]
      const [f, m, r] = g.wheels_ahead_m.map((x: number) => new Vector3(x, y, g.wheel_radius_m - high)) as [Vector3, Vector3, Vector3]
      const about = (p: Vector3, at: Vector3, turn: number) => p.clone().sub(at).applyAxisAngle(Y, turn).add(at)
      return [about(f, pivot, rocker + front), ...[m, r].map((p) => about(about(p, hinge, bogie), pivot, rocker + rear))]
    })
    for (const hub of hubs(d.telemetry.leg_deg[last])) expect(world('rover', 1, last, hub.toArray()).dot(up) - g.wheel_radius_m).toBeCloseTo(0, 1.7)
    const [down, folded] = [hubs(undefined), hubs(Array(8).fill(0))]
    down.forEach((p, i) => expect(folded[i]!.z - p.z).toBeGreaterThan(0.3))
  })
  it('follows both while they are joined, and the stage once it has gone', () => {
    const { scene, cut, last } = crane()
    const eye = scene.craft[0]!.eye as (k: number) => [number, number, number]
    const middle = world('rover', 0, 0, [0, 0, 0]).lerp(world('rover', 1, 0, [0, 0, 0]), 0.5)
    expect(world('rover', 0, 0, eye(0)).distanceTo(middle)).toBeLessThan(1e-6)
    expect(Math.hypot(...eye(cut - 1))).toBeGreaterThan(3.5)
    expect(Math.hypot(...eye(last))).toBeLessThan(1e-9)
  })
  it('marks each phase, the first wheel down and the cut, and no wheel for the one that drops the rover', () => {
    const { r, d } = crane()
    const all = events(r)
    expect(all.map((e) => e.label)).toEqual(expect.arrayContaining(['Landed', 'Warm Up', 'Approach', 'Constant Velocity', 'Constant Deceleration', 'Throttle Down', 'Deploy', 'Ready', 'First Contact', 'Stop', 'Bridles Cut', 'Burn', 'Coast']))
    for (const [label, key] of [['First Contact', 'touch_time_s'], ['Bridles Cut', 'cut_s']] as const) {
      const late = all.find((e) => e.label === label)!.time - d.results[key]
      expect(late).toBeGreaterThanOrEqual(-1e-9)
      expect(late).toBeLessThan(0.07)
    }
    const lost = events(open('dropped').r)
    expect(lost.find((e) => e.label === 'Bridles Cut')!.time).toBeLessThan(lost.find((e) => e.label === 'First Contact')?.time ?? Infinity)
  })
  it('names the two craft apart, and shows the line the ground is noticed by', () => {
    const { r, by } = crane()
    expect(['position_m', 'rover_position_m', 'rover_tilt_deg', 'speed'].map((k) => by(k).label)).toEqual(['Stage Position', 'Rover Position', 'Rover Tilt', 'Stage Speed'])
    expect(stateOf(signals(r), 'rover').some((s) => s.label.startsWith('Stage'))).toBe(false)
    expect(stateOf(signals(r), 'stage').some((s) => s.label.startsWith('Rover'))).toBe(false)
    expect(by('effective_mass_kg').limits).toEqual([{ label: 'Down Below', value: 1300 }])
    expect(by('thrust_n').limits).toEqual([{ label: 'Max', value: 3200 }])
    expect(by('swing_deg').limits).toEqual([{ label: 'Max', value: 1 }])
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
