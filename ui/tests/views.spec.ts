import { expect, test, type Page } from '@playwright/test'
import { backend } from './backend'
import { setup } from './setup'

/** The Problem, Craft and Campaign views. */
const errors: string[] = []
test.beforeEach(({ page }) => {
  errors.length = 0
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
})
test.afterEach(() => expect(errors).toEqual([]))

const shot = (page: Page, name: string) => page.screenshot({ path: `test-results/${test.info().project.name}/${name}.png` })
async function start(page: Page, change: (s: ReturnType<typeof setup>) => void = () => {}) {
  const s = setup()
  change(s)
  await page.addInitScript(backend, s)
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_min_fuel')
}
const tab = (page: Page, id: string) => page.locator(`.tab[data-panel="${id}"]`).click()
const open = (page: Page, name: string) => page.getByRole('list', { name: 'Recorded runs' }).getByRole('button', { name: new RegExp(name) }).click()
const campaign = (page: Page) => page.getByRole('list', { name: 'Recorded campaigns' }).getByRole('button').click()

test('the problem is stated with its equations and this run\'s numbers', async ({ page }) => {
  await start(page)
  await tab(page, 'problem')
  await expect(page.getByText('on the least propellant')).toBeVisible()
  await expect(page.locator('.equations math')).toHaveCount(5)
  await expect(page.locator('.equations merror')).toHaveCount(0)
  await expect(page.getByRole('table', { name: 'Symbols' }).getByRole('row', { name: /Most Thrust/i })).toContainText('22000 N')
  await shot(page, 'problem')
  // A second could only repeat it.
  await page.evaluate(() => (window as any).backend.menu('add-problem'))
  await expect(page.locator('.tab', { hasText: 'Problem' })).toHaveCount(1)
})

test('every problem can be read and its craft seen', async ({ page }) => {
  await start(page)
  for (const name of ['blue_ghost_m1', 'docking', 'szmuk2018', 'mars_touchdown', 'carter1991']) {
    await open(page, `^${name}\\S* (?!.*Failed)`)
    await tab(page, 'problem')
    await expect(page.locator('.equations math').first()).toBeVisible()
    expect(await page.locator('.equations merror, .equations [mathcolor]').count()).toBe(0)
    await shot(page, `problem-${name}`)
    await tab(page, 'craft')
    if (name === 'carter1991') await expect(page.getByText('No Shape Recorded')).toBeVisible()
    else await expect(page.locator('.model canvas')).toBeVisible()
    await page.waitForTimeout(name === 'blue_ghost_m1' ? 1500 : 300) // Its model is megabytes.
    await shot(page, `craft-${name}`)
  }
})

test('the craft\'s numbers say where they came from', async ({ page }) => {
  await start(page)
  await open(page, '^docking ')
  await tab(page, 'craft')
  const table = page.getByRole('table', { name: 'Craft' })
  await expect(table.getByRole('row', { name: /^Mass 10000 kg/ })).toBeVisible()
  await expect(table.getByText('Not Stated').first()).toBeVisible()
  const pick = page.getByRole('group', { name: 'Craft' })
  await expect(pick.getByRole('button', { name: 'Chaser' })).toHaveAttribute('aria-pressed', 'true')
  await pick.getByRole('button', { name: 'Target' }).click()
  await expect(pick.getByRole('button', { name: 'Target' })).toHaveAttribute('aria-pressed', 'true')
})

test('a problem that cannot be described still shows its run', async ({ page }) => {
  await start(page, (s) => { s.descriptions = {} })
  await tab(page, 'problem')
  await expect(page.getByText('Could Not Describe This Run')).toBeVisible()
  await expect(page.locator('.empty.fail')).toHaveCount(0) // The run itself did not fail.
  await tab(page, 'craft')
  await expect(page.locator('.model canvas')).toBeVisible()
})

test('a campaign shows its landings, intervals and failures', async ({ page }) => {
  await start(page)
  await campaign(page)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_spread')
  await expect(page.locator('header .verdict')).toHaveCount(0) // It is not one run that passed or failed.
  await expect(page.getByText('197 of 200, 98.5%')).toBeVisible()
  await expect(page.getByText('95.68% to 99.49%')).toBeVisible()
  const zone = page.getByRole('img', { name: 'Landing Zone' })
  await expect(zone.locator('circle.landed')).toHaveCount(197)
  await expect(zone.locator('path.missed')).toHaveCount(3)
  await expect(zone.locator('ellipse')).toHaveCount(3)
  await expect(page.locator('.whisker')).toHaveCount(1 + 5 * 3)
  await shot(page, 'campaign')
  await page.getByRole('img', { name: /Over Time/ }).hover()
  await expect(page.locator('.note.corner')).toContainText('Median')
  await shot(page, 'campaign-lower')
  await open(page, '^docking ')
  await expect(page.getByRole('region', { name: 'Campaign' })).toHaveCount(0)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('docking')
})

test('a campaign is drawn in space, from afar and at the landing', async ({ page }) => {
  await start(page)
  await campaign(page)
  const paths = page.getByRole('region', { name: 'Flight Paths' })
  await expect(paths.locator('canvas')).toBeVisible()
  await expect(paths.locator('.legend')).toContainText('95% of Flights')
  await page.waitForTimeout(500)
  await shot(page, 'paths')
  const far = await paths.locator('canvas').screenshot()
  await paths.getByRole('button', { name: 'Landing' }).click()
  await page.waitForTimeout(300)
  await shot(page, 'paths-landing')
  expect((await paths.locator('canvas').screenshot()).equals(far)).toBe(false)
})

test('a campaign recorded before there were tubes still opens', async ({ page }) => {
  await start(page, (s) => { for (const [id, text] of Object.entries(s.campaigns!)) { const d = JSON.parse(text); delete d.corridor; s.campaigns![id] = JSON.stringify(d) } })
  await campaign(page)
  await expect(page.getByRole('img', { name: 'Landing Zone' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Flight Paths' })).toHaveCount(0)
})

test('the plan moves when guidance changes it', async ({ page }) => {
  await start(page)
  await open(page, '^mars_descent_replanned ')
  const legend = page.locator('.trajectory .legend')
  await expect(legend).toContainText('Plan 1 of 11')
  await expect(legend).not.toContainText('Earlier Plans')
  await page.waitForTimeout(500)
  await shot(page, 'plan-first')
  await page.locator('[data-event="Plan 2"]').click()
  await expect(legend).toContainText('Plan 2 of 11')
  await expect(legend).toContainText('Earlier Plans')
  await shot(page, 'plan-second')
  await page.locator('[data-event="Plan 7"]').click()
  await expect(legend).toContainText('Plan 7 of 11')
  await shot(page, 'plan-seventh')
})

test('ellipses are drawn where the numbers say', async ({ page }) => {
  await start(page)
  await campaign(page)
  // The share of the dots inside each drawn ellipse is the share the library counted.
  const inside = await page.getByRole('img', { name: 'Landing Zone' }).evaluate((svg: SVGSVGElement) => {
    const marks = [...svg.querySelectorAll<SVGGraphicsElement>('circle.landed, path.missed')].map((m) => { const b = m.getBBox(); return [b.x + b.width / 2, b.y + b.height / 2] as const })
    return [...svg.querySelectorAll<SVGEllipseElement>('ellipse')].map((e) => {
      const back = e.transform.baseVal.consolidate()!.matrix.inverse()
      return marks.filter(([x, y]) => { const p = Object.assign(svg.createSVGPoint(), { x, y }).matrixTransform(back); return (p.x / e.rx.baseVal.value) ** 2 + (p.y / e.ry.baseVal.value) ** 2 <= 1 }).length
    })
  })
  expect(inside).toEqual([107, 191, 198])
})

test('one run of a campaign opens in full, or says why not', async ({ page }) => {
  await start(page)
  await campaign(page)
  await page.getByRole('button', { name: 'Run 158' }).click()
  await expect(page.locator('.campaign [role=alert]')).toHaveText('error: no such run')
  await page.getByRole('button', { name: 'Run 42' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_weak_engine')
  await expect(page.locator('header .verdict')).toHaveText('Failed')
  expect(await page.evaluate(() => (window as any).backend.calls.filter((c: any) => c[0] === 'run_member').at(-1)[1])).toEqual({ id: 'mars_descent_spread-d48478fc', index: 42 })
})
