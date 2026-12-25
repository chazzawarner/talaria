import { invoke } from '@tauri-apps/api/core'
import { api } from './api'
import { addPanel } from './dock'
import { openCampaign, openMember, openRun, runScenario, useStore } from './store'

const pause = (ms: number) => new Promise((r) => setTimeout(r, ms))

/** These are meant to fail. Every other scenario is meant to pass. */
const FAIL = ['artemis_iii_orion_not_told.yaml', 'clearspace_1_too_fast.yaml', 'crew_dragon_off_centre.yaml', 'docking_too_fast.yaml', 'mars_descent_infeasible.yaml', 'mars_touchdown_tips_over.yaml', 'perseverance_let_go_too_soon.yaml', 'starship_engine_out.yaml', 'starship_refuelling_unsettled.yaml']

/** Drives the real program in a hidden window: list, run, open, draw. See scripts/smoke.sh. */
export async function smoke() {
  let ok = true
  const began = performance.now()
  const expect = (what: string, good: boolean) => { ok &&= good; void invoke('smoke_line', { line: `${((performance.now() - began) / 1000).toFixed(1).padStart(5)} s  ${good ? 'ok  ' : 'FAIL'} ${what}` }) }
  try {
    await pause(500)
    const { algorithms } = await api.scenario('mars_descent.yaml')
    expect(`guidance algorithms: ${algorithms.join(', ')}`, algorithms.length > 0)
    const webgl = !!document.createElement('canvas').getContext('webgl2')
    expect('WebGL 2 is available in this WebView', webgl)
    for (const scenario of (await api.list()).scenarios) {
      await runScenario(scenario, null)
      const s = useStore.getState()
      if (s.job.state === 'broken') { expect(`${scenario}: ${s.job.output.trim().split('\n').at(-1)}`, false); continue }
      expect(`${scenario}: recorded and opened, ${s.record?.verdict.reason ?? s.openError ?? 'no record'}`, s.record?.name === scenario.replace('.yaml', ''))
      await pause(400)
      const title = document.querySelector('header .verdict')?.textContent
      expect(`  title says ${title}`, title === (FAIL.includes(scenario) ? 'Failed' : 'Passed'))
      expect('  a 3D view opened', !!document.querySelector('.trajectory canvas'))
      const plots = document.querySelectorAll('.strip canvas').length
      expect(`  ${plots} plots`, s.record?.time.length ? plots >= 4 : plots === 0)
    }
    // The library answers for the craft and the problem, and the new panels draw what it says.
    for (const [panel, drawn] of [['problem', '.equations math'], ['craft', '.craft-view .part']] as const) {
      addPanel(panel)
      for (let i = 0; i < 50 && !document.querySelector(drawn); i++) await pause(100)
      expect(`${panel} panel`, !!document.querySelector(drawn))
    }
    for (const c of (await api.list()).campaigns) {
      await openCampaign(c.id)
      await pause(300)
      const dots = document.querySelectorAll('.campaign [role=img] .landed, .campaign [role=img] .missed').length
      expect(`campaign ${c.name}: ${c.passed} of ${c.runs} passed, ${dots} landings drawn`, c.runs > 0 && dots === c.runs)
      await openMember(3)
      expect(`  run 3 of it: ${useStore.getState().record?.verdict.reason ?? useStore.getState().memberError}`, !!useStore.getState().record && !useStore.getState().campaign)
    }
    // The edited run goes through the window itself: open it, weaken the engine, press Run.
    useStore.setState({ draft: { scenario: 'mars_descent_min_fuel.yaml', edits: { 'scenario.truth.thrust_scale': 0.8 } }, composing: true })
    const button = () => document.querySelector<HTMLButtonElement>('dialog .primary')
    for (let i = 0; i < 50 && button()?.disabled !== false; i++) await pause(100)
    button()?.click()
    for (let i = 0; i < 100 && useStore.getState().composing; i++) await pause(100)
    const weak = useStore.getState().record
    expect(`edited run: ${weak?.name}, ${weak?.verdict.reason}. ${weak?.description}`, weak?.name === 'mars_descent_min_fuel_edited' && !weak.verdict.passed && weak.description.includes('Thrust Scale: 0.8 (was 1)'))
    const first = (await api.list()).runs[0]!
    for (const [id, done] of [['new-run', () => !!document.querySelector('dialog[open]')], ['faster', () => useStore.getState().speed === 2], ['toggle-sidebar', () => !document.querySelector('.sidebar')], [`run:${first.id}`, () => useStore.getState().id === first.id]] as const) {
      await invoke('smoke_choose', { id })
      await pause(300)
      expect(`menu ${id}`, done())
    }
    for (const r of (await api.list()).runs) { await openRun(r.id); expect(`reopened ${r.id}`, !!useStore.getState().record) }
  } catch (e) {
    expect(String(e), false)
  }
  await invoke('smoke_done', { ok })
}
