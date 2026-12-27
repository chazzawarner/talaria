import { expect, test, type Page } from '@playwright/test'
import { backend, type Setup } from './backend'
import { NEVER_FLEW, setup } from './setup'

/** Each browser keeps its own pictures. */
const shots = () => `test-results/${test.info().project.name}/`

const errors: string[] = []
test.beforeEach(({ page }) => {
  errors.length = 0
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
})
test.afterEach(() => expect(errors).toEqual([]))

async function start(page: Page, extra: Record<string, string> = {}, wait: Setup['wait'] = {}) {
  const s = setup(extra)
  await page.addInitScript(backend, { ...s, wait: { ...s.wait, ...wait } })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_min_fuel')
}
const open = (page: Page, name: string) => page.getByRole('list', { name: 'Recorded runs' }).getByRole('button', { name: new RegExp(name) }).click()
const menu = (page: Page, id: string) => page.evaluate((i) => (window as any).backend.menu(i), id)
/** Everything on screen that says, in red, that the open run failed. */
const alarms = (page: Page) => page.locator('header .verdict.fail, .stage .verdict, .failures, tr.fail, .empty.fail').evaluateAll((all) => [...new Set(all.map((e) => e.closest('table') ?? e))].length)

async function sameInstant(page: Page) {
  const t = await page.getByTestId('playhead').getAttribute('data-time')
  await expect(page.getByTestId('viewport-time')).toHaveAttribute('data-time', t!)
  await expect(page.getByTestId('time')).toHaveText(`${Number(t).toFixed(2)} s`)
  return Number(t)
}

/**
 * How many seconds of flight pass in each real second of playback, from `play` to `pause`. Both are read
 * on the browser's own frame clock, so a machine too slow to draw many frames gives the same answer.
 */
async function rate(page: Page, seconds: number, play: () => Promise<void>, pause: () => Promise<void>) {
  const head = page.getByTestId('playhead')
  await head.evaluate((el) => {
    const seen: [number, number][] = []
    Object.assign(window, { seen })
    const note = () => seen.push([Number(document.timeline.currentTime) / 1000, Number(el.getAttribute('data-time'))])
    new MutationObserver(note).observe(el, { attributeFilter: ['data-time'] })
  })
  const flown = async () => Number(await head.getAttribute('data-time'))
  const from = await flown()
  await play()
  await expect.poll(flown).toBeGreaterThan(from + seconds)
  await pause()
  const seen = await page.evaluate(() => (window as unknown as { seen: [number, number][] }).seen)
  const [first, last] = [seen[0]!, seen.at(-1)!]
  return (last[1] - first[1]) / (last[0] - first[0])
}

// If Chromium falls back to SwiftShader, every test still passes, only far more slowly.
test('Chromium on Linux does not draw with SwiftShader', async ({ page, browserName }) => {
  test.skip(browserName !== 'chromium' || process.platform !== 'linux', 'only Chromium on Linux is told what to draw with')
  const renderer = await page.evaluate(() => {
    const gl = document.createElement('canvas').getContext('webgl2')
    const info = gl?.getExtension('WEBGL_debug_renderer_info')
    return info ? String(gl!.getParameter(info.UNMASKED_RENDERER_WEBGL)) : 'no WebGL'
  })
  console.log(`Chromium draws with ${renderer}`)
  expect(renderer).not.toMatch(/SwiftShader|no WebGL/)
  if (process.env.CI) expect(renderer).toContain('llvmpipe')
})

test('a passing run says so once and draws', async ({ page }) => {
  await start(page)
  expect(await alarms(page)).toBe(0)
  await expect(page.locator('header .verdict')).toHaveText('Passed')
  await expect(page.getByText('Passed', { exact: false }).filter({ hasText: /^Passed/ })).toHaveCount(1)
  await expect(page.locator('.strip canvas')).toHaveCount(5)
  await expect(page.locator('.trajectory canvas')).toBeVisible()
  await page.keyboard.press('End')
  await page.waitForTimeout(400)
  await page.screenshot({ path: shots() + 'passed.png' })
})

test('the title is centred and the result opens its details', async ({ page }) => {
  await start(page)
  const mid = async (sel: string) => { const b = (await page.locator(sel).boundingBox())!; return [b.x, b.x + b.width] as const }
  const [left, right] = await mid('header h1')
  expect((await mid('.result'))[0] - right).toBeLessThan(12)
  expect(Math.abs((left + right) / 2 - 720)).toBeLessThan(2)
  const details = page.getByRole('region', { name: 'Run Details' })
  const button = page.getByRole('button', { name: 'Passed', exact: true })
  await expect(details).toHaveCount(0)
  await button.hover()
  await expect(details).toContainText('Target Reached')
  await expect(details).toContainText('All 13 Passed')
  await details.hover() // Moving onto the details must not close them.
  await expect(details).toBeVisible()
  await page.screenshot({ path: shots() + 'details.png' })
  await page.mouse.move(700, 700)
  await expect(details).toHaveCount(0)
  await button.focus()
  await page.keyboard.press('Enter')
  await expect(details).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(details).toHaveCount(0)
})

test('one instant everywhere: click, drag, keys and playback', async ({ page }) => {
  await start(page)
  const strips = page.locator('.strip .plot')
  await expect(strips).toHaveCount(5)
  for (const [i, f] of [[0, 0.3], [2, 0.6], [4, 0.8]] as const) {
    const b = (await strips.nth(i).boundingBox())!
    await page.mouse.move(b.x + b.width * f, b.y + 20)
    await page.mouse.down()
    await page.mouse.move(b.x + b.width * f + 30, b.y + 20)
    await page.mouse.up()
    await sameInstant(page)
    // The cursor is drawn where the pointer is, and at the time the plot's own axis gives it.
    const head = (await page.getByTestId('playhead').boundingBox())!
    expect(Math.abs(head.x + head.width / 2 - (b.x + b.width * f + 30))).toBeLessThan(2)
  }
  const before = await sameInstant(page)
  await page.keyboard.press('ArrowRight')
  expect((await sameInstant(page)) - before).toBeCloseTo(0.02, 6)
  await page.keyboard.press('Home')
  const space = () => page.keyboard.press('Space')
  const speed = await rate(page, 1, space, space)
  expect(speed).toBeGreaterThan(0.95)
  expect(speed).toBeLessThan(1.05)
  await sameInstant(page)
})

test('a crash is said twice at most: by the title, and by what failed', async ({ page }) => {
  await start(page)
  await menu(page, 'open-run')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_weak_engine')
  expect(await alarms(page)).toBe(2)
  await expect(page.locator('header .verdict')).toHaveText('Failed')
  await expect(page.getByRole('list', { name: 'Failed Checks' }).getByRole('listitem')).toHaveCount(2)
  await page.locator('[data-panel=checks]').click()
  await expect(page.getByRole('table', { name: 'Checks' }).getByRole('row').nth(0)).toContainText('Flight: Terminal Position Error')
  await expect(page.locator('.failures')).toHaveCount(0)
  expect(await alarms(page)).toBe(2)
  await page.locator('[data-panel=trajectory]').click()
  await expect(page.locator('.label-3d.end')).toHaveCount(1)
  await expect(page.locator('.after')).toBeVisible()
  await page.keyboard.press('End')
  await expect(page.getByRole('region', { name: 'Thrust', exact: true })).toContainText('Ended')
  for (let i = 0; i < 4; i++) await page.keyboard.press('Shift+ArrowLeft')
  await page.waitForTimeout(400)
  await page.screenshot({ path: shots() + 'crashed.png' })
  await menu(page, 'theme-dark')
  await page.waitForTimeout(500)
  await page.screenshot({ path: shots() + 'crashed-other-theme.png' })
})

test('a run that never flew is a failure, not an empty screen', async ({ page }) => {
  await start(page)
  await open(page, 'infeasible')
  await expect(page.locator('header .verdict')).toHaveText('Failed')
  expect(await alarms(page)).toBe(1)
  await expect(page.getByText('Nothing Was Flown')).toHaveCount(1)
  await page.waitForTimeout(400)
  await page.screenshot({ path: shots() + 'refused.png' })
  await page.locator('[data-panel=checks]').click()
  await expect(page.getByText('No Checks Ran')).toBeVisible()
  await expect(page.getByText('No Signals Recorded')).toBeVisible()
  await expect(page.locator('.playback')).toHaveCount(0)
})

test('a torn record is a failure and leaves nothing of the last run on screen', async ({ page }) => {
  await start(page, { torn: '{"schema":' })
  await open(page, 'torn')
  await expect(page.locator('header .verdict')).toHaveText('Failed')
  expect(await alarms(page)).toBe(2)
  await expect(page.locator('.strip, .trajectory, table.data')).toHaveCount(0)
})

test('runs a scenario from the menu and opens the result', async ({ page }) => {
  await start(page)
  await menu(page, 'new-run')
  await page.getByRole('combobox', { name: 'Scenario' }).selectOption('weak.yaml')
  await expect(page.getByLabel('Intervals')).toHaveValue('100')
  await page.getByRole('combobox', { name: 'Guidance' }).selectOption('polynomial')
  await expect(page.getByLabel('Intervals')).toHaveCount(0)
  const hold = (on: boolean) => page.evaluate((on) => { (window as any).backend.hold = on }, on)
  await hold(true) // A slow machine could otherwise look after the run was over.
  await page.getByRole('button', { name: 'Run Scenario' }).click()
  await expect(page.getByRole('button', { name: /^Running/ })).toBeDisabled()
  await hold(false)
  await expect(page.locator('header .verdict')).toHaveText('Failed')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.locator('.run[aria-current=true]')).toContainText('weak_engine')
  expect(await page.evaluate(() => (window as any).backend.calls.filter((c: any) => c[0] === 'run_scenario'))).toEqual([['run_scenario', { scenario: 'weak.yaml', guidance: 'polynomial', changes: {} }]])
})

test('a scenario that records nothing says so and keeps the open run', async ({ page }) => {
  await start(page)
  await page.getByRole('button', { name: 'New Run' }).click()
  await page.waitForTimeout(150)
  await page.screenshot({ path: shots() + 'new-run.png' })
  await page.getByRole('button', { name: 'Run Scenario' }).click()
  await expect(page.locator('.broken')).toHaveText('Nothing was recorded for broken.yaml')
  await expect(page.getByText('error: bad scenario')).toBeVisible()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_min_fuel')
})

test('edits settings, refuses bad ones, and sends only what changed', async ({ page }) => {
  await start(page)
  await menu(page, 'new-run')
  await page.getByRole('combobox', { name: 'Scenario' }).selectOption('weak.yaml')
  const group = (name: string) => page.getByRole('group', { name, exact: true })
  const go = page.getByRole('button', { name: 'Run Scenario' })
  await expect(page.getByLabel('Run Name')).toHaveValue('mars_descent_min_fuel')
  await group('Start').getByLabel('Position Up').fill('1200')
  await expect(page.getByLabel('Run Name')).toHaveValue('mars_descent_min_fuel_edited')
  await group('Flight Time').getByRole('combobox').selectOption('Fixed Time')
  await go.click()
  await expect(page.locator('.problem')).toHaveText('Fixed: enter a number')
  await expect(group('Flight Time').getByLabel('Fixed', { exact: true })).toBeFocused()
  await group('Flight Time').getByLabel('Fixed', { exact: true }).fill('45')
  await group('Actual Conditions').getByRole('spinbutton', { name: 'Thrust Scale' }).fill('0')
  await go.click()
  await expect(page.locator('.problem')).toHaveText('Thrust Scale: must be above 0')
  await group('Actual Conditions').getByRole('spinbutton', { name: 'Thrust Scale' }).pressSequentially('.85')
  await group('Flight Limits').getByLabel('Glide Slope Half Angle').fill('')
  await group('Vehicle').getByRole('spinbutton', { name: 'Max Thrust' }).fill('15000')
  await group('Vehicle').getByRole('button', { name: 'Reset Max Thrust to 22000 N' }).click()
  await expect(group('Vehicle').getByRole('spinbutton', { name: 'Max Thrust' })).toHaveValue('22000')
  await page.locator('.settings').evaluate((e) => { e.scrollTop = 0 })
  await page.screenshot({ path: shots() + 'edited.png' })
  await go.click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  const sent = await page.evaluate(() => (window as any).backend.calls.filter((c: any) => c[0] === 'run_scenario').map((c: any) => c[1].changes))
  expect(sent).toHaveLength(1)
  const { 'scenario.description': description, ...rest } = sent[0]
  expect(rest).toEqual({
    'scenario.initial.position_m': [300, -150, 1200], 'scenario.final_time': { fixed_s: 45 }, 'scenario.truth.thrust_scale': 0.85,
    'scenario.constraints.glide_slope_half_angle_deg': null, 'scenario.name': 'mars_descent_min_fuel_edited',
  })
  expect(description).toContain('Actual Conditions, Thrust Scale: 0.85 (was 1)')
  // The next "what if" starts from this one; another scenario starts clean.
  await menu(page, 'new-run')
  await expect(group('Start').getByLabel('Position Up')).toHaveValue('1200')
  await page.getByRole('combobox', { name: 'Scenario' }).selectOption('broken.yaml')
  await expect(group('Start').getByLabel('Position Up')).toHaveValue('1500')
})

test('a scenario file that cannot be read cannot be run', async ({ page }) => {
  await start(page)
  await menu(page, 'new-run')
  await page.getByRole('combobox', { name: 'Scenario' }).selectOption('torn.yaml')
  await expect(page.locator('.broken')).toHaveText('Could not read torn.yaml')
  await expect(page.getByText('bad yaml')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Run Scenario' })).toBeDisabled()
})

test('panels can be dragged, repeated, closed and are remembered', async ({ page }) => {
  await start(page)
  const box = async (id: string) => (await page.locator(`[data-panel="${id}"]`).boundingBox())!
  // Take Checks out of its tab and drop it on the lower edge of Signals.
  const from = await box('checks')
  const over = (await page.locator('.signals').boundingBox())!
  await page.mouse.move(from.x + 20, from.y + 12)
  await page.mouse.down()
  await page.mouse.move(from.x + 60, from.y + 60, { steps: 5 })
  await page.mouse.move(over.x + over.width / 2, over.y + over.height - 25, { steps: 12 })
  await page.waitForTimeout(100)
  await page.screenshot({ path: shots() + 'dragging.png' })
  await page.mouse.up()
  await expect(page.getByRole('table', { name: 'Checks' })).toBeVisible()
  await page.locator('.tab[data-panel="trajectory"]').click() // The tab beside Checks took its place.
  await expect(page.locator('.trajectory')).toBeVisible()
  expect((await box('checks')).y).toBeGreaterThan(300)
  // A second Signals panel keeps its own choice of signals.
  await menu(page, 'add-signals')
  await expect(page.locator('[data-panel="signals-2"]')).toBeVisible()
  await page.locator('.signals').last().getByRole('button', { name: 'Speed' }).click()
  await page.waitForTimeout(300)
  await page.screenshot({ path: shots() + 'custom.png' })
  const y = (await box('checks')).y
  await page.reload()
  await expect(page.locator('[data-panel="signals-2"]')).toBeVisible()
  await expect.poll(async () => Math.abs((await box('checks')).y - y)).toBeLessThan(3)
  await expect(page.getByRole('button', { name: 'Speed', pressed: true })).toHaveCount(1)
  for (const name of ['Signals 2', 'Checks', 'Signals', 'Problem', 'Craft', 'Trajectory']) await page.getByRole('button', { name: `Close ${name}`, exact: true }).click()
  await expect(page.getByText('No Panels Open')).toBeVisible()
  // The logo has a drawing for each theme and changes with it.
  const drawn: string[] = []
  for (const theme of ['light', 'dark']) {
    await menu(page, `theme-${theme}`)
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    await expect.poll(() => page.locator('.logo').evaluate((e: HTMLImageElement) => e.complete && e.naturalWidth)).toBeGreaterThan(0)
    drawn.push((await page.locator('.logo').getAttribute('src'))!)
    await page.screenshot({ path: `${shots()}empty-${theme}.png` })
  }
  expect(drawn[0]).not.toBe(drawn[1])
  await page.getByRole('button', { name: 'Reset Layout' }).click()
  await expect(page.locator('.trajectory')).toBeVisible()
  await page.getByRole('button', { name: 'Add Panel' }).first().click()
  await page.getByRole('menuitem', { name: 'Trajectory' }).click()
  await expect(page.locator('[data-panel="trajectory-2"]')).toBeVisible()
  await page.getByRole('button', { name: 'Expand or Restore' }).first().click()
  await expect(page.locator('.signals')).toBeHidden()
})

test('the camera zooms, turns and follows', async ({ page }) => {
  await start(page)
  const at = (kind: string) => page.locator(`.label-3d.${kind}`).evaluate((e) => { const m = new DOMMatrix(getComputedStyle(e).transform); return [m.e, m.f] as const })
  const gap = async () => { const [a, b] = [await at('now'), await at('target')]; return Math.hypot(a[0] - b[0], a[1] - b[1]) }
  const press = async (name: string) => { await page.getByRole('group', { name: 'Camera' }).getByRole('button', { name }).click(); await page.waitForTimeout(150) }
  const centred = async () => { const [[x, y], view] = [await at('now'), (await page.locator('.trajectory').boundingBox())!]; return Math.hypot(x - view.width / 2, y - view.height / 2) }
  let far = 0
  await expect.poll(async () => { const last = far; far = await gap(); return far > 0 && far === last }).toBe(true)
  await press('Zoom In')
  await expect.poll(gap).toBeGreaterThan(far * 1.2)
  await press('Reset')
  await expect.poll(gap).toBeCloseTo(far, 0)
  await page.getByRole('button', { name: 'View From Up' }).click()
  await page.waitForTimeout(150)
  await page.screenshot({ path: shots() + 'from-up.png' })
  await press('Reset')
  await press('Follow')
  for (const jump of ['Next Event', 'Next Event', 'Previous Event']) {
    await page.getByRole('button', { name: jump }).click()
    await page.waitForTimeout(150)
    await expect.poll(centred).toBeLessThan(2)
  }
  await page.screenshot({ path: shots() + 'follow.png' })
  await expect(page.locator('.label-3d.now.far')).toHaveCount(0)
  await page.waitForTimeout(200)
  await page.screenshot({ path: shots() + 'lander.png' })
  await page.keyboard.press('End')
  await page.waitForTimeout(300)
  await page.screenshot({ path: shots() + 'landed.png' })
})

test('hovering reads out a moment, and clicking goes there', async ({ page }) => {
  await start(page)
  await page.waitForTimeout(400)
  const state = page.getByRole('status', { name: 'State' })
  const time = async () => Number(await page.getByTestId('playhead').getAttribute('data-time'))
  // On a plot: that signal alone.
  const plot = (await page.locator('.plot[data-signal=velocity_m_s]').boundingBox())!
  await page.mouse.move(plot.x + plot.width * 0.6, plot.y + 30)
  await expect(state.getByRole('row')).toHaveCount(2)
  await expect(state).toContainText('Velocity')
  await expect(page.locator('.playhead.ghost')).toHaveCount(1)
  await expect(page.locator('.label-3d.ghost')).toHaveCount(1)
  expect(await time()).toBe(0)
  await page.screenshot({ path: shots() + 'hover-plot.png' })
  // On the path: everything, then go there.
  const view = (await page.locator('.trajectory').boundingBox())!
  const ghost = await page.locator('.label-3d.ghost').evaluate((e) => { const m = new DOMMatrix(getComputedStyle(e).transform); return [m.e, m.f] })
  await page.mouse.move(view.x + ghost[0]!, view.y + ghost[1]!)
  await expect(state).toContainText('Position')
  await expect(state).toContainText('Throttle')
  await page.screenshot({ path: shots() + 'hover-path.png' })
  const says = Number((await state.locator('strong').textContent())!.replace(' s', ''))
  await page.mouse.click(view.x + ghost[0]!, view.y + ghost[1]!)
  expect(await time()).toBeCloseTo(says, 1)
  expect(says).toBeGreaterThan(3)
  // From here the lander, drawn to scale, is a speck, so a dot marks it.
  await expect(page.locator('.label-3d.now.far')).toHaveCount(1)
  // Turning the camera is not a click.
  const before = await time()
  await page.mouse.move(view.x + 90, view.y + 150)
  await expect(state).toHaveCount(0)
  await page.mouse.down()
  await page.mouse.move(view.x + 200, view.y + 180, { steps: 4 })
  await page.mouse.up()
  expect(await time()).toBe(before)
})

/** Rests the pointer on a plot until its tooltip shows. */
async function rest(page: Page, signal: string) {
  await expect(async () => {
    const b = (await page.locator('.strip', { has: page.getByText(signal, { exact: true }) }).locator('.plot').boundingBox())!
    await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2)
    await page.mouse.move(b.x + b.width / 2 + 1, b.y + b.height / 2)
    await expect(page.locator('.signals .state')).toContainText(signal, { timeout: 300 })
  }).toPass()
}

test('a run that never flew can open under a resting pointer', async ({ page }) => {
  await start(page)
  await rest(page, 'Velocity')
  await menu(page, `run:${NEVER_FLEW}`)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_infeasible')
  await expect(page.locator('.state')).toHaveCount(0)
})

test('a panel can be covered under a resting pointer', async ({ page }) => {
  await start(page)
  await page.locator('[data-panel="signals"]').click({ position: { x: 20, y: 10 } })
  await rest(page, 'Velocity')
  await menu(page, 'add-trajectory')
  await expect(page.locator('[data-panel="trajectory-2"]')).toBeVisible()
  await page.locator('[data-panel="signals"]').click({ position: { x: 20, y: 10 } })
  await expect(page.locator('.strip')).toHaveCount(5)
  await expect(page.locator('.state')).toHaveCount(0)
})

test('a tooltip never names a plot that has moved away', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 520 })
  await start(page)
  await rest(page, 'Velocity')
  await page.mouse.wheel(0, 300)
  await expect(page.locator('.state')).toHaveCount(0)
  await page.setViewportSize({ width: 1440, height: 900 })
  await rest(page, 'Velocity')
  await menu(page, 'toggle-sidebar')
  await expect(page.locator('.state')).toHaveCount(0)
})

test('a run asked for while the app starts is the one that opens', async ({ page }) => {
  await page.addInitScript(backend, { ...setup(), wait: { list_workspace: 300, open_run: 100 } })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Talaria')
  await page.waitForTimeout(250)
  await menu(page, `run:${NEVER_FLEW}`)
  await page.waitForTimeout(600)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_infeasible')
})

test('more panels do not mean more alarms', async ({ page }) => {
  await start(page)
  await menu(page, 'open-run')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('mars_descent_weak_engine')
  expect(await alarms(page)).toBe(2)
  await page.locator('[data-panel="signals"]').click({ position: { x: 20, y: 10 } })
  await menu(page, 'add-trajectory')
  await expect(page.locator('.trajectory:visible')).toHaveCount(2)
  await expect.poll(() => alarms(page)).toBe(2)
  // A second list of the same checks would only repeat it, so asking again shows the one there is.
  await menu(page, 'add-checks')
  await menu(page, 'add-checks')
  await expect(page.locator('[data-panel^="checks"]')).toHaveCount(1)
  await expect(page.locator('table.data')).toBeVisible()
  await expect.poll(() => alarms(page)).toBe(2)
})

test('switching runs over and over keeps working', async ({ page }) => {
  await start(page)
  await menu(page, 'open-run')
  for (let i = 0; i < 6; i++) {
    await open(page, i % 2 ? 'min_fuel' : 'infeasible')
    await page.waitForTimeout(80)
  }
  await expect(page.locator('header .verdict')).toHaveText('Passed')
  await expect(page.locator('.label-3d.end')).toHaveCount(0)
})

test('speed, events and the sidebar', async ({ page }) => {
  await start(page)
  await menu(page, 'open-run')
  await expect(page.locator('[data-event]')).toHaveCount(3)
  await page.getByRole('button', { name: /^Go to Crashed/ }).click()
  expect(await sameInstant(page)).toBeCloseTo(20.77, 2)
  await menu(page, 'previous-event')
  const top = await sameInstant(page)
  expect(top).toBeGreaterThan(11)
  expect(top).toBeLessThan(12)
  await page.keyboard.press('Home')
  await page.getByLabel('Playback Speed').selectOption('5')
  await page.keyboard.press('Home')
  const press = (name: string) => () => page.getByRole('button', { name, exact: true }).click()
  const speed = await rate(page, 4, press('Play'), press('Pause'))
  expect(speed).toBeGreaterThan(4.75)
  expect(speed).toBeLessThan(5.25)
  await sameInstant(page)
  const before = (await page.locator('.signals').boundingBox())!.width
  await page.getByRole('button', { name: 'Hide Runs' }).click()
  await expect(page.locator('.sidebar')).toHaveCount(0)
  await expect.poll(async () => (await page.locator('.signals').boundingBox())!.width).toBeGreaterThan(before + 80)
  await sameInstant(page)
  await page.screenshot({ path: shots() + 'no-sidebar.png' })
  await page.reload()
  await expect(page.locator('header .verdict')).toBeVisible()
  await expect(page.locator('.sidebar')).toHaveCount(0)
  await menu(page, 'toggle-sidebar')
  await expect(page.locator('.sidebar')).toBeVisible()
})

test('fits a small window', async ({ page }) => {
  await page.setViewportSize({ width: 960, height: 600 })
  await start(page)
  await page.waitForTimeout(400)
  await page.screenshot({ path: shots() + 'small.png' })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(960)
  await menu(page, 'new-run')
  await page.getByRole('button', { name: 'Run Scenario' }).click()
  await expect(page.locator('.broken')).toBeVisible()
  await page.screenshot({ path: shots() + 'small-new-run.png' })
  const box = (await page.getByRole('dialog').boundingBox())!
  expect(box.y).toBeGreaterThanOrEqual(0)
  expect(box.y + box.height).toBeLessThanOrEqual(600)
  await expect(page.getByRole('button', { name: 'Run Scenario' })).toBeInViewport({ ratio: 1 })
})

const PROBLEMS: [string, 'Passed' | 'Failed', string[]][] = [
  ['docking', 'Passed', ['Range', 'Closing Speed', 'Lateral Offset', 'Ring Stroke', 'Thruster Force']],
  ['docking_too_fast', 'Failed', ['Range', 'Closing Speed', 'Lateral Offset', 'Ring Stroke', 'Thruster Force']],
  ['mars_touchdown', 'Passed', ['Position', 'Velocity', 'Leg Stroke', 'Thrust', 'Contact Force', 'Tilt']],
  ['mars_touchdown_tips_over', 'Failed', ['Position', 'Velocity', 'Leg Stroke', 'Thrust', 'Contact Force', 'Tilt']],
  ['szmuk2018_out_of_plane', 'Passed', ['Position', 'Velocity', 'Thrust', 'Tilt', 'Turn Rate', 'Gimbal']],
  ['blue_ghost_m1', 'Passed', ['Altitude', 'Velocity', 'Thrust', 'RCS Firing', 'Tilt', 'Leg Crush']],
  ['crew_dragon_demo2', 'Passed', ['Range', 'Closing Speed', 'Lateral Offset', 'Misalignment', 'Thrusters Firing', 'Ring Stroke']],
  ['crew_dragon_off_centre', 'Failed', ['Range', 'Closing Speed', 'Lateral Offset', 'Misalignment', 'Thrusters Firing', 'Ring Stroke']],
  ['artemis_iii_docking', 'Passed', ['Range', 'Closing Speed', 'Lateral Offset', 'Thrusters Firing', 'Target Thrusters Firing', 'Pair Attitude Error']],
  ['artemis_iii_orion_not_told', 'Failed', ['Range', 'Closing Speed', 'Lateral Offset', 'Thrusters Firing', 'Target Thrusters Firing', 'Pair Attitude Error']],
  ['clearspace_1_proba_1', 'Passed', ['Gap', 'Turn Rate', 'Lateral Offset', 'Arm Joints', 'Arm Load', 'Thrusters Firing']],
  ['clearspace_1_too_fast', 'Failed', ['Gap', 'Turn Rate', 'Lateral Offset', 'Arm Joints', 'Arm Load', 'Thrusters Firing']],
  ['perseverance', 'Passed', ['Rover Position', 'Stage Velocity', 'Lean', 'Engine Thrust', 'Mass Held Up', 'Bridle Pull']],
  ['perseverance_let_go_too_soon', 'Failed', ['Rover Position', 'Stage Velocity', 'Lean', 'Engine Thrust', 'Mass Held Up', 'Bridle Pull']],
  ['starship_flight15', 'Passed', ['Height Above Arms', 'Velocity', 'Pitch', 'Throttle', 'Flap Fold', 'Arm Travel']],
  ['starship_engine_out', 'Failed', ['Height Above Arms', 'Velocity', 'Pitch', 'Throttle', 'Flap Fold', 'Arm Travel']],
  ['starship_refuelling', 'Passed', ['Range', 'Closing Speed', 'Chaser Propellant', 'Target Propellant', 'Flow', 'Attitude Error']],
  ['starship_refuelling_unsettled', 'Failed', ['Range', 'Closing Speed', 'Chaser Propellant', 'Target Propellant', 'Flow', 'Attitude Error']],
  ['carter1991_case3', 'Passed', ['Position', 'Velocity', 'Burns', 'Error Of Linear Plan']],
]
for (const [name, verdict, plots] of PROBLEMS)
  test(`${name} opens, draws and plays`, async ({ page }) => {
    // Without a graphics card each frame of a real place and a modelled craft is slow to draw.
    if (/^(blue_ghost|crew_dragon|starship|artemis|clearspace|perseverance)/.test(name) && process.platform === 'linux') test.setTimeout(180_000)
    await start(page)
    await open(page, `^${name} `)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(name)
    await expect(page.locator('header .verdict')).toHaveText(verdict)
    expect(await alarms(page)).toBe(verdict === 'Passed' ? 0 : 2)
    expect((await page.locator('.strip').evaluateAll((all) => all.map((e) => e.getAttribute('aria-label')))).sort()).toEqual([...plots].sort())
    await expect(page.locator('.trajectory canvas')).toBeVisible()
    for (const [i, key] of ['Home', 'Middle', 'End'].entries()) {
      if (key === 'Middle') { const b = (await page.locator('.track').boundingBox())!; await page.mouse.click(b.x + b.width * 0.4, b.y + b.height / 2) } else await page.keyboard.press(key)
      await sameInstant(page)
      await page.waitForTimeout(300)
      await page.screenshot({ path: shots() + `${name}-${i}.png` })
    }
    // Close to, with the pointer on the craft: its whole state.
    await page.getByRole('button', { name: 'Follow' }).click()
    await page.waitForTimeout(300) // The label moves when the next frame is drawn.
    const now = (await page.locator('.label-3d.now i').boundingBox())!
    await page.mouse.move(now.x + now.width / 2, now.y + now.height / 2)
    await expect(page.getByRole('status', { name: 'State' })).toBeVisible()
    await page.waitForTimeout(200)
    await page.screenshot({ path: shots() + `${name}-close.png` })
    const [card, view] = [(await page.getByRole('status', { name: 'State' }).boundingBox())!, (await page.locator('.trajectory').boundingBox())!]
    expect(card.x + card.width).toBeLessThanOrEqual(view.x + view.width)
    await page.keyboard.press('Home')
    await page.getByRole('button', { name: 'Play', exact: true }).click()
    await expect.poll(async () => Number(await page.getByTestId('playhead').getAttribute('data-time'))).toBeGreaterThan(0)
    await page.locator('header .result button').click()
    await expect(page.getByRole('region', { name: 'Run Details' })).toBeVisible()
    await page.screenshot({ path: shots() + `${name}-details.png` })
  })

test('a problem without a choice of guidance offers none, and its settings can be changed', async ({ page }) => {
  await start(page)
  await menu(page, 'new-run')
  await page.getByRole('combobox', { name: 'Scenario' }).selectOption('docking.yaml')
  await expect(page.getByLabel('Run Name')).toHaveValue('docking')
  await expect(page.getByRole('combobox', { name: 'Guidance' })).toHaveCount(0)
  await page.getByRole('group', { name: 'Chaser', exact: true }).getByLabel('Mass', { exact: true }).fill('9000')
  await page.screenshot({ path: shots() + 'new-docking.png' })
  await page.getByRole('button', { name: 'Run Scenario' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  const [sent] = await page.evaluate(() => (window as any).backend.calls.filter((c: any) => c[0] === 'run_scenario').map((c: any) => c[1]))
  expect(sent).toMatchObject({ scenario: 'docking.yaml', guidance: null, changes: { 'scenario.chaser.mass_kg': 9000, 'scenario.name': 'docking_edited' } })
  // Start attitude may be left out, and then only whole.
  await menu(page, 'new-run')
  await page.getByRole('combobox', { name: 'Scenario' }).selectOption('szmuk2018_out_of_plane.yaml')
  await page.getByLabel('Attitude y').fill('5')
  await page.getByRole('button', { name: 'Run Scenario' }).click()
  await expect(page.locator('.problem')).toHaveText('Attitude x: enter a number')
})

test('a phase of a flight can be changed', async ({ page }) => {
  await start(page)
  await menu(page, 'new-run')
  await page.getByRole('combobox', { name: 'Scenario' }).selectOption('blue_ghost_m1.yaml')
  const phase = page.getByRole('group', { name: 'Pitch Over' })
  await phase.getByLabel('Duration').fill('55')
  await phase.getByLabel('Target Up').fill('520')
  await phase.scrollIntoViewIfNeeded()
  await page.screenshot({ path: shots() + 'new-moon.png' })
  await page.getByRole('button', { name: 'Run Scenario' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  const [sent] = await page.evaluate(() => (window as any).backend.calls.filter((c: any) => c[0] === 'run_scenario').map((c: any) => c[1]))
  expect(sent).toMatchObject({ changes: { 'scenario.flight.phases.1.duration_s': 55, 'scenario.flight.phases.1.target_m': [-95, -70, 520] } })
})

test('a run that records nothing after its window was closed still says so', async ({ page }) => {
  await start(page)
  await menu(page, 'new-run')
  await page.evaluate(() => { (window as any).backend.setup.wait.run_scenario = 2500 })
  await page.getByRole('button', { name: 'Run Scenario' }).click()
  await page.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.locator('.broken')).toHaveText('Nothing was recorded for broken.yaml')
})

test('design system page', async ({ page }) => {
  // Tall from the start. Chromium has twice failed to take a full-page picture, which resizes the page, while
  // other tests drew in 3D. It could not be made to happen again, so the resize is only the likely cause.
  await page.setViewportSize({ width: 1440, height: 2600 })
  await page.goto('/design.html')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(2600)
  await page.screenshot({ path: shots() + 'design.png' })
})
