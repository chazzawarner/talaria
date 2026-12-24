/** The order in which answers arrive is not ours to choose. fast-check tries many orders on the real store. */
import * as fc from 'fast-check'
import { expect, test, vi } from 'vitest'

const { answers } = vi.hoisted(() => {
  Object.assign(globalThis, { localStorage: { getItem: () => null, setItem: () => {} } })
  return { answers: {} as Record<string, unknown> }
})
vi.mock('./api', () => ({ api: answers }))
const store = await import('./store')

const record = (name: string) => JSON.stringify({
  schema: 'talaria.run/1', passed: true, outcome: 'landed', checks: [], telemetry: { time_s: [0] }, scenario: { name, frame: 'f' },
  guidance: { algorithm: 'g', status: 's', final_time_s: 0, diagnostics: {} },
})
const ACTS = {
  open: (run: string) => { void store.openRun(run); return run },
  pick: () => { void store.pickRun(); return 'picked' },
  cancelPick: () => { void store.pickRun() },
  recordAgain: (_: string, disk: Record<string, number>) => { disk.A!++ },
  refresh: () => { void store.refresh() },
  run: (_: string, disk: Record<string, number>) => { if (disk.New === undefined) void store.runScenario('x', null) },
}
type Act = keyof typeof ACTS

/** Does the acts in turn, lets every answer arrive in any order, then compares. */
const inAnyOrder = (acts: Act[], check: (asked: string, disk: Record<string, number>) => void) => fc.assert(fc.asyncProperty(
  fc.scheduler(), fc.array(fc.record({ act: fc.constantFrom(...acts), run: fc.constantFrom('A', 'B', 'C') }), { minLength: 1, maxLength: 6 }), async (s, steps) => {
    const disk: Record<string, number> = { A: 0, B: 0, C: 0 }
    const list = () => ({ root: '', scenarios: [], runs: Object.keys(disk).map((id) => ({ id, created_utc: String(disk[id]) })) })
    const later = <T,>(value: T, label: string) => s.schedule(Promise.resolve(value), label)
    let picked: string | null = null
    Object.assign(answers, {
      list: () => later(list(), 'list'), open: (id: string) => later(record(`${id}${disk[id]}`), `open ${id}`), pick: () => later(picked, 'pick'),
      run: () => { disk.New = 0; return later({ id: 'New', output: '' }, 'run') },
    })
    store.useStore.setState({ job: { state: 'idle' }, listing: undefined })
    const ready = Promise.all([store.openRun('A'), store.refresh()])
    await s.waitFor(ready)
    let asked = 'A'
    for (const { act, run } of steps) {
      picked = act === 'pick' ? record('picked') : null
      asked = ACTS[act](run, disk) ?? asked
    }
    await s.waitIdle()
    check(asked, disk)
  }), { numRuns: 1000 })
const shown = () => store.useStore.getState().record?.name.replace(/\d$/, '')

test('the run last clicked is the one that opens', () => inAnyOrder(['open'], (asked) => expect(shown()).toBe(asked)))
test('cancelling the file picker changes nothing', () => inAnyOrder(['open', 'cancelPick'], (asked) => expect(shown()).toBe(asked)))
test('a run recorded again never takes the place of the one asked for', () => inAnyOrder(['open', 'recordAgain', 'refresh'], (asked) => expect(shown()).toBe(asked)))
test('a new run is in the list, whichever answer comes last', () => inAnyOrder(['run', 'refresh'], (_, disk) =>
  expect(store.useStore.getState().listing!.runs.map((r) => r.id)).toEqual(Object.keys(disk))))

test('a run that records nothing opens the window that says so, even if it was closed', async () => {
  const { useStore, runScenario, compose } = store
  answers.run = async () => { compose(false); return { id: null, output: 'error: bad scenario' } }
  compose(true)
  await runScenario('x', null)
  expect(useStore.getState()).toMatchObject({ composing: true, job: { state: 'broken', output: 'error: bad scenario' } })
})
