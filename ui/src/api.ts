import { invoke } from '@tauri-apps/api/core'
import type { Listing } from './bindings/Listing'
import type { RunResult } from './bindings/RunResult'
import type { Changes, ScenarioFile } from './settings'

export const api = {
  list: () => invoke<Listing>('list_workspace'),
  open: (id: string) => invoke<string>('open_run', { id }),
  pick: () => invoke<string | null>('pick_run'),
  scenario: async (scenario: string) => JSON.parse(await invoke<string>('open_scenario', { scenario })) as ScenarioFile,
  run: (scenario: string, guidance: string | null, changes: Changes) => invoke<RunResult>('run_scenario', { scenario, guidance, changes }),
}
