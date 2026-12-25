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

test('the problem is stated in the standard form, with this run\'s numbers', async ({ page }) => {
  await start(page)
  await tab(page, 'problem')
  const part = (name: string) => page.getByRole('region', { name, exact: true })
  for (const [name, lines] of [['Minimise', 1], ['Over', 1], ['Dynamics', 3], ['Limits', 3], ['Start', 3], ['End', 2]] as const) await expect(part(name).locator('math')).toHaveCount(lines)
  await expect(page.locator('.equations h2, .equations h3')).toHaveText(['Minimise', 'Over', 'Subject To', 'Dynamics', 'Limits', 'Start', 'End'])
  await expect(page.locator('.equations merror')).toHaveCount(0)
  await expect(page.getByRole('table', { name: 'Given' }).getByRole('row', { name: /Most Thrust/ })).toContainText('22000 N')
  // Every word on the page is a name or a number. The library's sentences are for the command line.
  await expect(page.locator('.posed p, .posed li p')).toHaveCount(0)
  await shot(page, 'problem')
  // A second could only repeat it.
  await page.evaluate(() => (window as any).backend.menu('add-problem'))
  await expect(page.locator('.tab', { hasText: 'Problem' })).toHaveCount(1)
})

test('choosing a limit marks its symbols and its shape, and a symbol its lines', async ({ page }) => {
  await start(page)
  await tab(page, 'problem')
  const canvas = page.locator('.drawing canvas')
  const limit = page.getByRole('region', { name: 'Limits' }).getByRole('button', { name: /Glide Slope/ })
  const on = page.locator('.given tr.on')
  await expect(limit).toBeVisible()
  await expect(on).toHaveCount(0)
  await page.waitForTimeout(400)
  const plain = await canvas.screenshot()
  await limit.click()
  await expect(on).toHaveCount(2) // The angle, and the target it is measured from.
  await expect(on.filter({ hasText: 'Glide Slope' })).toHaveCount(1)
  await page.mouse.move(0, 0)
  await page.waitForTimeout(300)
  expect((await canvas.screenshot()).equals(plain)).toBe(false)
  await shot(page, 'problem-limit')
  await page.getByRole('button', { name: 'Mass Without Propellant' }).click()
  await expect(page.locator('.line.on')).toHaveCount(2) // The tank's limit and the starting mass.
  await page.getByRole('button', { name: 'Mass Without Propellant' }).click()
  await expect(page.locator('.line.on, .given tr.on')).toHaveCount(0)
})

for (const name of ['blue_ghost_m1', 'docking', 'szmuk2018', 'mars_touchdown', 'carter1991', 'crew_dragon_demo2', 'starship_flight15', 'starship_refuelling', 'artemis_iii_docking', 'clearspace_1_proba_1', 'perseverance']) {
  test(`the problem of ${name} can be read and its craft seen`, async ({ page, browserName }) => {
    const heavy = /^(blue_ghost|crew_dragon|starship|artemis|clearspace|perseverance)/.test(name) // Their models are megabytes.
    if (heavy && process.platform === 'linux') {
      test.skip(browserName === 'chromium' && name !== 'blue_ghost_m1', 'too slow without a graphics card')
      test.setTimeout(180_000)
    }
    await start(page)
    await open(page, `^${name}\\S* (?!.*Failed)`)
    await tab(page, 'problem')
    await expect(page.locator('.equations math').first()).toBeVisible()
    await page.waitForTimeout(400)
    expect(await page.locator('.equations merror, .equations [mathcolor]').count()).toBe(0)
    await shot(page, `problem-${name}`)
    await tab(page, 'craft')
    if (name === 'carter1991') await expect(page.getByText('No Shape Recorded')).toBeVisible()
    else await expect(page.locator('.model canvas')).toBeVisible()
    await page.waitForTimeout(heavy ? 1500 : 300)
    await shot(page, `craft-${name}`)
  })
}

test('the craft is a tree of parts, tied to the model', async ({ page }) => {
  await start(page)
  await open(page, '^docking ')
  await tab(page, 'craft')
  const tree = page.getByRole('list', { name: 'Parts' })
  await expect(tree.locator('.part')).toHaveText(['Chaser', 'Port', 'Body', 'Capture Ring', 'Target', 'Port', 'Body'])
  await expect(tree.getByRole('table', { name: 'Chaser' }).getByRole('row', { name: 'Mass 10000 kg' })).toBeVisible()
  await expect(page.getByText(/Not Stated|Chosen|Published/)).toHaveCount(0)
  const pick = page.getByRole('group', { name: 'Craft' })
  await expect(pick.getByRole('button', { name: 'Chaser' })).toHaveAttribute('aria-pressed', 'true')
  await tree.getByRole('button', { name: 'Close Target' }).click()
  await expect(tree.locator('.part')).toHaveCount(5)
  // Choosing a part of the other craft shows that craft.
  await tree.getByRole('button', { name: 'Target', exact: true }).click()
  await expect(pick.getByRole('button', { name: 'Target' })).toHaveAttribute('aria-pressed', 'true')
  await pick.getByRole('button', { name: 'Chaser' }).click()
  await page.waitForTimeout(400)
  const canvas = page.locator('.model canvas')
  const plain = await canvas.screenshot()
  await tree.getByRole('button', { name: 'Capture Ring', exact: true }).click()
  await page.mouse.move(0, 0)
  await page.waitForTimeout(300)
  expect((await canvas.screenshot()).equals(plain)).toBe(false)
  await shot(page, 'craft-part')
})

test('pressing a part of the model chooses it in the tree', async ({ page }) => {
  await start(page)
  await open(page, '^mars_touchdown ')
  await tab(page, 'craft')
  await page.waitForTimeout(500)
  const box = (await page.locator('.model canvas').boundingBox())!
  const tree = page.getByRole('list', { name: 'Parts' })
  await page.mouse.click(box.x + box.width * 0.46, box.y + box.height * 0.4)
  await expect(tree.getByRole('button', { name: 'Body', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await page.mouse.click(box.x + 8, box.y + box.height * 0.5)
  await expect(tree.locator('[aria-pressed=true]')).toHaveCount(0)
})

test('parts follow the flight, or are moved by hand within their limits', async ({ page }) => {
  await start(page)
  await open(page, '^szmuk2018')
  await tab(page, 'craft')
  const [canvas, sliders] = [page.locator('.model canvas'), page.locator('.hand input')]
  await expect(canvas).toBeVisible()
  await expect(sliders).toHaveCount(0)
  await page.getByRole('button', { name: 'By Hand' }).click()
  await expect(sliders).toHaveCount(3)
  const swivel = page.getByRole('slider', { name: /^Swivel 0/ })
  expect([await swivel.getAttribute('min'), await swivel.getAttribute('max')]).toEqual(['0', '20'])
  await page.waitForTimeout(400)
  const straight = await canvas.screenshot()
  await swivel.fill('20')
  await expect(page.locator('.hand')).toContainText('20°')
  await page.waitForTimeout(300)
  expect((await canvas.screenshot()).equals(straight)).toBe(false)
  for (const name of ['Dimensions', 'Axes']) await page.getByRole('button', { name }).click()
  await page.waitForTimeout(300)
  await shot(page, 'craft-by-hand')
  await page.getByRole('button', { name: 'Follow Flight' }).click()
  await expect(sliders).toHaveCount(0)
})

test('only what a run records can be marked on its craft', async ({ page }) => {
  await start(page)
  await tab(page, 'craft')
  const show = page.getByRole('group', { name: 'Marks' }).getByRole('button')
  await expect(show).toHaveText(['Thrust', 'Dimensions', 'Axes']) // This lander is a point with a size to draw.
  await open(page, '^blue_ghost_m1 ')
  await expect(show).toHaveText(['Thrust', 'Centre Of Mass', 'Contact', 'Dimensions', 'Axes'])
  for (const name of ['Contact', 'Dimensions']) await page.getByRole('button', { name, exact: true }).click()
  await page.getByRole('button', { name: 'Open Thrusters' }).or(page.getByRole('button', { name: 'Close Thrusters' })).first().waitFor()
  await page.getByRole('button', { name: 'Thruster 3', exact: true }).click()
  await page.waitForTimeout(1500)
  await shot(page, 'craft-marked')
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
  await expect(page.locator('.told > p')).toHaveCount(0)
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
  const legend = page.locator('.trajectory .legend').first()
  const said = await legend.locator('li').allTextContents()
  expect(said).toEqual(expect.arrayContaining(['Current Plan', 'Earlier Plans']))
  const canvas = page.locator('.trajectory canvas').first()
  await page.waitForTimeout(500)
  const first = await canvas.screenshot()
  await shot(page, 'plan-first')
  for (const plan of ['Plan 2', 'Plan 7']) {
    await page.locator(`[data-event="${plan}"]`).click()
    await page.waitForTimeout(300)
    expect(await legend.locator('li').allTextContents()).toEqual(said) // A legend that changes has to be read again.
    expect((await canvas.screenshot()).equals(first)).toBe(false)
  }
  await shot(page, 'plan-seventh')
})

test('a change of landing site is marked, and the legend stays the same', async ({ page }) => {
  await start(page)
  await open(page, '^blue_ghost_m1 ')
  const legend = page.locator('.trajectory .legend').first()
  const said = await legend.locator('li').allTextContents()
  expect(said).toEqual(expect.arrayContaining(['Aim Point', 'Landing Site', 'Earlier Landing Site', 'Landing Circle, 3 m']))
  const [now, before] = [page.locator('.label-3d.site'), page.locator('.label-3d.before')]
  await expect(now).toHaveCount(1)
  await expect(now).toHaveText('')
  await expect(before).toHaveCount(0)
  const moves = page.locator('[data-event="New Landing Site"]')
  await expect(moves).toHaveCount(2)
  for (const [i, text] of ['Site Moved 90 m', 'Site Moved 28 m'].entries()) {
    await moves.nth(i).dispatchEvent('click') // These two are 20 s apart on a line of 12 minutes.
    await expect(now).toHaveText(text)
    await expect(before).toHaveCount(i + 1)
    expect(await legend.locator('li').allTextContents()).toEqual(said)
    await page.waitForTimeout(1500) // The Moon is megabytes.
    await shot(page, `site-${i + 1}`)
    await page.getByRole('button', { name: 'Reset' }).click()
    await shot(page, `site-${i + 1}-far`)
    await page.getByRole('button', { name: 'Follow' }).click()
  }
  await page.locator('[data-event="First Contact"]').dispatchEvent('click')
  await page.waitForTimeout(500)
  await shot(page, 'site-landed')
})

test('the docking corridor is drawn in the flight and in the problem', async ({ page }) => {
  await start(page)
  await open(page, '^docking ')
  await expect(page.locator('.trajectory .legend').first()).toContainText('Approach Corridor')
  await page.waitForTimeout(400)
  await shot(page, 'corridor')
  await tab(page, 'problem')
  await page.getByRole('button', { name: /Closes In While In The Corridor/ }).click()
  await expect(page.locator('.given tr.on')).toHaveCount(2)
  await page.waitForTimeout(400)
  await shot(page, 'corridor-problem')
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
