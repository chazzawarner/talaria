/** What must hold whatever anyone does. Bombadil clicks, types, drags and reorders answers at random, and
 *  checks every rule after each step. A new rule needs a planted bug in plants.ts that it catches. */
import { always, eventually, now } from '@antithesishq/bombadil'
import { actions, extract, registerCustomAction, weighted, type Point } from '@antithesishq/bombadil/browser'
import { clicks, hovers, inputs, reload, scroll, waitOnce } from '@antithesishq/bombadil/browser/defaults/actions'
import type { Backend } from '../backend'
export { noConsoleErrors, noUncaughtExceptions, noUnhandledPromiseRejections } from '@antithesishq/bombadil/browser/defaults/properties'

type Page = Window & { backend?: Backend; recorded?: Record<string, { passed: boolean; times: number[] }> }

const ui = extract(({ document: d, window }) => {
  const w = window as Page
  const b = w.backend
  const title = d.querySelector('header h1')?.textContent ?? ''
  const run = w.recorded?.[title]
  const marks = [...d.querySelectorAll('[data-testid=playhead], [data-testid=viewport-time]')].map((e) => e.getAttribute('data-time')).filter((t) => t !== null)
  const slider = d.querySelector('[role=slider]')?.getAttribute('aria-valuenow')
  const under = b?.pointer && d.elementFromPoint(...b.pointer)?.closest('.strip')?.getAttribute('aria-label')
  // An expanded panel covers the others without taking them away, so ask whose panel is on top. The list of
  // failures itself lets the pointer through.
  const seen = (e: Element) => { const r = e.getBoundingClientRect(); return (e.closest('.panel') ?? e).contains(d.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)) }
  return {
    title, asked: b?.asked ?? null, settled: !!b && b.waiting === 0 && w.performance.now() - b.idleSince > 40,
    times: slider ? [...marks, slider] : marks, clock: d.querySelector('[data-testid=time]')?.textContent ?? null,
    unrecorded: !!run && marks.some((t) => !run.times.includes(Number(t))),
    verdict: d.querySelector('header .verdict')?.textContent ?? null, passed: run?.passed ?? null,
    alarms: new Set([...d.querySelectorAll('header .verdict.fail, .stage .verdict, .failures, tr.fail, .empty.fail')].filter(seen).map((e) => e.closest('table') ?? e)).size,
    tip: d.querySelector('.signals .state th[scope=row]')?.textContent ?? null, under: under ?? null,
  }
})

/** "Viewport, plots and timeline always show the same instant." */
export const oneInstant = always(() => {
  const { times, clock } = ui.current
  return new Set(times).size <= 1 && (!times.length || clock === null || clock === `${Number(times[0]).toFixed(2)} s`)
})
/** Nothing between recorded rows is ever shown. */
export const onlyRecordedTimes = always(() => !ui.current.unrecorded)
export const verdictIsTheRecords = always(() => ui.current.passed === null || ui.current.verdict === null || ui.current.passed === (ui.current.verdict === 'Passed'))
export const passedMeansNoAlarm = always(() => ui.current.verdict !== 'Passed' || ui.current.alarms === 0)
/** The panels need a moment to agree on which of them lists what failed. */
export const twoAlarmsAtMost = always(now(() => ui.current.alarms > 2).implies(eventually(() => ui.current.alarms <= 2).within(150, 'milliseconds')))
/** Once every answer is in, the run on screen is the last one asked for. */
export const askedRunOpens = always(() => !ui.current.settled || ui.current.asked === null || ui.current.asked === ui.current.title)
export const tooltipNamesItsPlot = always(now(() => ui.current.tip !== null && ui.current.tip !== ui.current.under).implies(eventually(() => ui.current.tip === null || ui.current.tip === ui.current.under).within(150, 'milliseconds')))

const menu = registerCustomAction('menu', async (_, w, id: string) => (w as Page).backend!.menu(id))
const rerecord = registerCustomAction('rerecord', async (_, w, id: string) => (w as Page).backend!.rerecord(id))
const COMMANDS = ['play', 'faster', 'slower', 'next-event', 'previous-event', 'reset-layout', 'add-trajectory', 'add-signals', 'add-checks', 'add-problem', 'add-craft', 'toggle-sidebar', 'open-run', 'new-run', 'theme-dark', 'theme-light']
const KEYS = [32, 35, 36, 37, 39] // Space, End, Home, Left, Right.

const runs = extract(({ window: w }) => (w as Page).backend?.setup.listed ?? [])
type Box = { x: number; y: number; w: number; h: number }
const boxes = (selector: string) => extract(({ document: d, window: w }) => [...d.querySelectorAll(selector)].map((e): Box => { const b = e.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height } })
  .filter((b) => b.w > 20 && b.h > 5 && b.x >= 0 && b.y >= 0 && b.x + b.w <= w.innerWidth && b.y + b.h <= w.innerHeight))
const surfaces = boxes('.plot, .track, .trajectory canvas')
const plots = boxes('.plot')
const dialog = extract(({ document: d }) => !!d.querySelector('dialog[open]'))
const tabs = boxes('.tab')
const at = (b: Box, x: number, y: number): Point => ({ x: b.x + b.w * x, y: b.y + b.h * y })
const nothing = { testId: null, id: null, role: null, accessibleName: null, tag: 'div', href: null, nameAttr: null, placeholder: null, inputType: null, textContent: null, structuralPath: 'surface' }

const point = (b: Box) => ({ Hover: { fingerprint: nothing, point: { x: [Math.ceil(b.x), Math.floor(b.x + b.w)] as [number, number], y: [Math.ceil(b.y), Math.floor(b.y + b.h)] as [number, number] } } })

export const anything = weighted([
  [6, clicks], [2, hovers], [2, inputs], [4, scroll], [6, waitOnce], [1, reload.when(() => Math.random() < 0.2)],
  [6, actions(() => runs.current.map((id) => menu(`run:${id}`)))],
  [4, actions(() => COMMANDS.map((id) => menu(id)))],
  [3, actions(() => runs.current.map((id) => rerecord(id)))],
  [4, actions(() => KEYS.map((code) => ({ PressKey: { code } })))],
  [3, actions(() => surfaces.current.map(point))],
  [8, actions(() => plots.current.map(point))],
  // Left to chance, few steps begin with a tooltip showing, and the new-run window covers the rest for too long.
  [12, actions(() => (ui.current.tip ? [...runs.current.map((id) => `run:${id}`), 'add-trajectory', 'toggle-sidebar'].map((id) => menu(id)) : []))],
  [12, actions(() => (dialog.current ? [{ PressKey: { code: 27 } }] : []))],
  [3, actions(() => surfaces.current.map((b) => ({ MouseDrag: { from: at(b, 0.3, 0.5), to: at(b, 0.8, 0.7), steps: [2, 8], delayMillis: [0, 20] } })))],
  [8, actions(() => tabs.current.flatMap((t) => surfaces.current.map((b) => ({ MouseDrag: { from: at(t, 0.2, 0.5), to: at(b, 0.9, 0.5), steps: [4, 10], delayMillis: [5, 20] } }))))],
])
