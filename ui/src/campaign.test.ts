import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { bins, parseCampaign, why } from './campaign'

const text = readFileSync('tests/campaigns/mars_descent_spread-d48478fc.json', 'utf8')
const changed = (change: (d: any) => void) => { const d = JSON.parse(text); change(d); return JSON.stringify(d) }

test('names what varies by the frame it is in', () => {
  const c = parseCampaign(text)
  expect(c.vary.find((v) => v.path === 'scenario.initial.position_m.0')).toMatchObject({ label: 'Position East', unit: 'm', kind: 'normal', by: 50 })
  expect(c.bands.map((b) => b.label)).toContain('Position Up')
  expect(why(c.failures[0]!)).toBe('Crashed: terminal velocity error')
})
test('refuses what it cannot trust', () => {
  expect(() => parseCampaign('{}')).toThrow('Unknown campaign type')
  expect(() => parseCampaign(changed((d) => { d.summary.passed = 200 }))).toThrow('contradicts')
  expect(() => parseCampaign(changed((d) => { delete d.runs[3].passed }))).toThrow('no result')
})
test('every value lands in a bin', () => {
  for (const values of [[1], [2, 2, 2], [0, 1, 2, 3, 10], Array.from({ length: 1000 }, (_, i) => Math.sin(i))])
    expect(bins(values).counts.reduce((a, b) => a + b)).toBe(values.length)
})
test('reads the tubes, and does without them in an older campaign', () => {
  const { corridor } = parseCampaign(text)
  expect(corridor!.tubes.map((t) => t.chance)).toEqual([0.5, 0.95])
  expect(corridor!.tubes.every((t) => t.semi.length === corridor!.centre.length)).toBe(true)
  // It starts where the flights do, from the target.
  expect(corridor!.centre[0]![2]).toBeGreaterThan(1400)
  expect(parseCampaign(changed((d) => { delete d.corridor })).corridor).toBeUndefined()
})
