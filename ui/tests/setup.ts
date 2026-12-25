import { readdirSync, readFileSync } from 'node:fs'
import type { Setup } from './backend'

const DIR = 'tests/fixtures/'
export const PASS = 'mars_descent_min_fuel-gfold-29dbdb85'
export const CRASH = 'mars_descent_weak_engine-gfold-8d528b73'
export const NEVER_FLEW = 'mars_descent_infeasible-gfold-6ec842fd'
/** Landing came first, and its schema is not named after it. */
const SCHEMA: Record<string, string> = { landing: 'talaria.scenario/1' }
export const setup = (extra: Record<string, string> = {}): Setup => {
  const records = { ...Object.fromEntries(readdirSync(DIR).map((f) => [f.replace('.json', ''), readFileSync(DIR + f, 'utf8')])), ...extra }
  const folder = (dir: string, name: (file: string, text: string) => string) => Object.fromEntries(readdirSync(dir).map((f) => { const text = readFileSync(dir + f, 'utf8'); return [name(f, text), text] }))
  return { records, campaigns: folder('tests/campaigns/', (f) => f.replace('.json', '')), descriptions: folder('tests/descriptions/', (_, text) => SCHEMA[JSON.parse(text).problem] ?? `talaria.${JSON.parse(text).problem}/1`), scenario: readFileSync('tests/scenario.json', 'utf8'), others: Object.fromEntries(readdirSync('tests/scenarios/').map((f) => [f.replace('.json', '.yaml'), readFileSync(`tests/scenarios/${f}`, 'utf8')])), listed: [PASS, ...Object.keys(records).filter((id) => id !== PASS && id !== CRASH)], recorded: CRASH, wait: { run_scenario: 300 } }
}
