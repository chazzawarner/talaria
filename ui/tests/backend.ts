/** Stands in for the Rust side at the point where the page calls it. The Playwright tests and the random
 *  runs share it. It runs inside the page, so it can use nothing from outside this function. */
export type Setup = {
  records: Record<string, string>
  scenario: string
  /** Scenario files that differ from that one, by file name. */
  others: Record<string, string>
  /** Recorded campaigns by folder name, and what the library says of each problem by its schema. */
  campaigns?: Record<string, string>
  descriptions?: Record<string, string>
  /** Newest first, as the library lists them. */
  listed: string[]
  /** What a scenario run records, and what the file picker returns. */
  recorded: string
  /** Longest wait for each answer, in ms. Random waits are drawn between 0 and this. */
  wait?: Partial<Record<string, number>>
  random?: boolean
}
export type Backend = {
  calls: [string, any][]
  menu: (id: string) => void
  /** Records a listed run again and gives the window focus, as after `talaria run` in a terminal. */
  rerecord: (id: string) => void
  setup: Setup
  /** The name of the run last asked for, and whether every answer to that has arrived. */
  asked: string | null
  waiting: number
  idleSince: number
  pointer: [number, number] | null
  cancelPick: boolean
  /** While true, a scenario run does not finish. */
  hold: boolean
}

export function backend(setup: Setup) {
  const { records, scenario, recorded, random } = setup
  const listed = [...setup.listed]
  const stamps: Record<string, number> = {}
  const heads: Record<string, object> = {}
  const nameOf = (id: string) => { try { return JSON.parse(records[id]!).scenario.name as string } catch { return 'Talaria' } }
  const head = (id: string) => {
    const created_utc = new Date(Date.UTC(2026, 11, 23, 21, 37, 10 + (stamps[id] ?? 0))).toISOString()
    try {
      const d = heads[id] ? undefined : JSON.parse(records[id]!)
      heads[id] ??= { id, name: d.scenario.name, description: d.scenario.description, problem: d.problem ?? null, algorithm: d.guidance?.algorithm ?? '', outcome: d.outcome, passed: d.passed, checks_total: d.checks.length, checks_failed: d.checks.filter((c: any) => !c.passed).length, error: null }
      return { ...heads[id], created_utc }
    } catch { return { id, name: id, description: '', problem: null, algorithm: '', outcome: '', passed: false, checks_total: 0, checks_failed: 0, created_utc: null, error: 'torn' } }
  }
  const callbacks: ((e: unknown) => void)[] = []
  let listener = -1
  const b: Backend = {
    calls: [], setup, asked: null, waiting: 0, idleSince: 0, pointer: null, cancelPick: false, hold: false,
    menu: (id) => { if (id.startsWith('run:')) b.asked = nameOf(id.slice(4)); callbacks[listener]!({ event: 'menu', id: 0, payload: id }) },
    rerecord: (id) => { stamps[id] = (stamps[id] ?? 0) + 1; dispatchEvent(new Event('focus')) },
  }
  const answer = async (cmd: string, args: any) => {
    const longest = setup.wait?.[cmd] ?? 0
    // What is on disk is read when asked for, and arrives later.
    const list = cmd === 'list_workspace' && { root: '/w', runs: listed.map(head), campaigns: Object.entries(setup.campaigns ?? {}).map(([id, text]) => { const d = JSON.parse(text); return { id, name: d.campaign.name, runs: d.summary.runs, passed: d.summary.passed, created_utc: null, error: null } }), scenarios: ['broken.yaml', 'torn.yaml', 'weak.yaml', ...Object.keys(setup.others)] }
    if (longest) await new Promise((r) => setTimeout(r, random ? Math.random() * longest : longest))
    if (list) return list
    if (cmd === 'open_run') return records[args.id]
    if (cmd === 'open_campaign') return setup.campaigns![args.id]
    if (cmd === 'describe_inputs') { const said = setup.descriptions?.[args.inputs.scenario.schema]; if (!said) throw 'nothing said'; return said }
    if (cmd === 'open_scenario') { if (args.scenario === 'torn.yaml') throw 'bad yaml'; return setup.others[args.scenario] ?? scenario }
    if (cmd === 'pick_run') { if (random ? Math.random() < 0.5 : b.cancelPick) return null; b.asked = nameOf(recorded); return records[recorded] }
    if (cmd === 'run_member' && args.index === 158) return { id: null, output: 'error: no such run' }
    if (cmd === 'run_scenario' || cmd === 'run_member') {
      while (b.hold) await new Promise((r) => setTimeout(r, 10))
      if (args.scenario === 'broken.yaml') return { id: null, output: 'error: bad scenario' }
      if (!listed.includes(recorded)) listed.push(recorded)
      b.asked = nameOf(recorded)
      return { id: recorded, output: 'outcome   crashed: FAIL' }
    }
  }
  addEventListener('pointermove', (e) => { b.pointer = [e.clientX, e.clientY] }, true)
  addEventListener('click', (e) => { const run = (e.target as Element).closest?.('button.run'); if (run) { const id = run.getAttribute('title')!.split('\n').at(-1)!; b.asked = setup.campaigns?.[id] ? JSON.parse(setup.campaigns[id]!).campaign.name : nameOf(id) } }, true)
  Object.assign(window, {
    backend: b, __TAURI_EVENT_PLUGIN_INTERNALS__: { unregisterListener() {} },
    __TAURI_INTERNALS__: {
      transformCallback: (f: (e: unknown) => void) => callbacks.push(f) - 1,
      invoke: async (cmd: string, args: any) => {
        if (cmd === 'plugin:event|listen') { listener = args.handler; return 1 }
        b.calls.push([cmd, args])
        b.waiting++
        try { return await answer(cmd, args) } finally { b.waiting--; b.idleSince = performance.now() }
      },
    },
  })
}
