/** Makes the pictures in the main README from real runs: `node scripts/screenshots.mjs RUNS_DIR OUT_DIR`.
 *  It draws the built page in WebKit, as the Mac app does, and opens no window. */
import { readdirSync, readFileSync } from 'node:fs'
import { webkit } from '@playwright/test'
import { build, preview } from 'vite'
import { backend } from '../tests/backend.ts'

const [runs, out] = process.argv.slice(2)
const records = Object.fromEntries(readdirSync(runs).map((id) => [id, readFileSync(`${runs}/${id}/run.json`, 'utf8')]))
const find = (name) => Object.keys(records).find((id) => JSON.parse(records[id]).scenario.name === name)

/** Name, how far along the clock, whether to stay close to the craft, and pixels per point. */
const SHOTS = [
  ['mars_touchdown', 0.215, true, 2],
  ['mars_descent_min_fuel', 0.5, false, 1.5],
  ['szmuk2018_out_of_plane', 0.45, false, 1.5],
  ['docking', 0.16, false, 1.5],
  ['carter1991_case3', 0.6, false, 1.5],
].flatMap((shot) => ['light', 'dark'].map((colorScheme) => [...shot, colorScheme]))

const outDir = 'node_modules/.screenshots'
await build({ logLevel: 'error', build: { outDir } })
const server = await preview({ build: { outDir }, preview: { port: 5197, strictPort: true } })
const browser = await webkit.launch()
await Promise.all(SHOTS.map(async ([name, at, close, deviceScaleFactor, colorScheme]) => {
  const id = find(name)
  if (!id) throw new Error(`no run of ${name} in ${runs}`)
  const page = await browser.newPage({ viewport: { width: 1200, height: 800 }, deviceScaleFactor, colorScheme })
  const failed = []
  page.on('pageerror', (e) => failed.push(e.message))
  await page.addInitScript(backend, { records: { [id]: records[id] }, scenario: '{}', others: {}, listed: [id], recorded: id })
  await page.goto('http://localhost:5197/')
  await page.locator('header h1', { hasText: name }).waitFor()
  await page.evaluate(() => window.backend.menu('toggle-sidebar'))
  if (close) await page.getByRole('button', { name: 'Follow' }).click()
  const track = await page.locator('.track').boundingBox()
  await page.mouse.click(track.x + track.width * at, track.y + track.height / 2)
  await page.mouse.move(600, 20)
  await page.waitForTimeout(800)
  await page.screenshot({ path: `${out}/${name}-${colorScheme}.png` })
  if (failed.length) throw new Error(`${name}: ${failed.join()}`)
}))
await browser.close()
await server.close()
