/** Makes the pictures in the main README from real runs: `node scripts/screenshots.mjs RUNS_DIR OUT_DIR`.
 *  It draws the built page in WebKit, as the Mac app does, and opens no window. */
import { execFileSync } from 'node:child_process'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { webkit } from '@playwright/test'
import { build, preview } from 'vite'
import { backend } from '../tests/backend.ts'

const [runs, out] = process.argv.slice(2)
const read = (name) => Object.fromEntries(readdirSync(runs).filter((id) => existsSync(`${runs}/${id}/${name}`)).map((id) => [id, readFileSync(`${runs}/${id}/${name}`, 'utf8')]))
const [records, campaigns] = [read('run.json'), read('campaign.json')]
const described = (id) => JSON.parse(execFileSync('uv', ['run', 'talaria', 'describe', '--json', `${runs}/${id}`], { encoding: 'utf8' }))
const find = (name) => Object.keys(records).find((id) => JSON.parse(records[id]).scenario.name === name)

/** Name, how far along the clock, whether to stay close to the craft, pixels per point, and which panel. */
const SHOTS = [
  ['mars_touchdown', 0.215, true, 2],
  ['mars_descent_min_fuel', 0.5, false, 1.5],
  ['szmuk2018_out_of_plane', 0.45, false, 1.5],
  ['docking', 0.16, false, 1.5],
  ['carter1991_case3', 0.6, false, 1.5],
  ['szmuk2018_out_of_plane', 0.45, false, 1.5, 'problem'],
  ['blue_ghost_m1', 0.45, false, 1.5, 'craft'],
].flatMap(([name, at, close, scale, panel]) => ['light', 'dark'].map((colorScheme) => [name, at, close, scale, panel, colorScheme]))

const outDir = 'node_modules/.screenshots'
await build({ logLevel: 'error', build: { outDir } })
const server = await preview({ build: { outDir }, preview: { port: 5197, strictPort: true } })
const browser = await webkit.launch()
await Promise.all(SHOTS.map(async ([name, at, close, deviceScaleFactor, panel, colorScheme]) => {
  const id = find(name)
  if (!id) throw new Error(`no run of ${name} in ${runs}`)
  const page = await browser.newPage({ viewport: { width: 1200, height: 800 }, deviceScaleFactor, colorScheme })
  const failed = []
  page.on('pageerror', (e) => failed.push(e.message))
  await page.addInitScript(backend, { records: { [id]: records[id] }, descriptions: panel ? { [JSON.parse(records[id]).scenario.schema]: JSON.stringify(described(id)) } : {}, scenario: '{}', others: {}, listed: [id], recorded: id })
  await page.goto('http://localhost:5197/')
  await page.locator('header h1', { hasText: name }).waitFor()
  await page.evaluate(() => window.backend.menu('toggle-sidebar'))
  if (close) await page.getByRole('button', { name: 'Follow' }).click()
  const track = await page.locator('.track').boundingBox()
  await page.mouse.click(track.x + track.width * at, track.y + track.height / 2)
  if (panel) await page.locator(`.tab[data-panel="${panel}"]`).click()
  await page.mouse.move(600, 20)
  await page.waitForTimeout(panel === 'craft' ? 3000 : 800)
  await page.screenshot({ path: `${out}/${panel ?? name}-${colorScheme}.png` })
  if (failed.length) throw new Error(`${name}: ${failed.join()}`)
}))
for (const colorScheme of Object.keys(campaigns).length ? ['light', 'dark'] : []) {
  const page = await browser.newPage({ viewport: { width: 1200, height: 800 }, deviceScaleFactor: 1.5, colorScheme })
  await page.addInitScript(backend, { records: {}, campaigns, scenario: '{}', others: {}, listed: [], recorded: '' })
  await page.goto('http://localhost:5197/')
  await page.getByRole('list', { name: 'Recorded campaigns' }).getByRole('button').first().click()
  await page.evaluate(() => window.backend.menu('toggle-sidebar'))
  await page.waitForTimeout(500)
  await page.screenshot({ path: `${out}/campaign-${colorScheme}.png` })
}
await browser.close()
await server.close()
