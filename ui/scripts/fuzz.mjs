// Random use of the interface, checked against the rules in tests/fuzz/spec.ts. No window opens.
//   npm run fuzz [seconds]   one minute by default
//   npm run fuzz:self        plants a bug for each rule and expects that rule to catch it
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { build, preview } from 'vite'
import { backend } from '../tests/backend.ts'
import { plants } from '../tests/fuzz/plants.mjs'
import { CRASH, setup } from '../tests/setup.ts'

process.env.NODE_ENV = 'development' // Keeps React's warnings, which count as failures.
const self = process.argv[2] === 'self'
const seconds = self ? 40 : Number(process.argv[2] ?? 60)
const OUT = 'fuzz-results'
rmSync(OUT, { recursive: true, force: true })
mkdirSync(OUT)

const s = setup()
s.listed.push(CRASH, 'torn')
s.records.torn = '{"schema":"talaria.run/1"'
const wait = { list_workspace: 60, open_run: 80, open_scenario: 60, pick_run: 80, run_scenario: 300 }
const recorded = Object.fromEntries(Object.values(s.records).flatMap((text) => { try { const d = JSON.parse(text); return [[d.scenario.name, { passed: d.passed, times: d.telemetry?.time_s ?? [] }]] } catch { return [] } }))
const script = `window.recorded=${JSON.stringify(recorded)};(${backend})(${JSON.stringify({ ...s, wait, random: true })})`

/** Builds the page, with one bug planted if given, and serves it. */
async function serve(port, plant) {
  const outDir = `node_modules/.fuzz/${port}`
  let planted = !plant
  const sow = { name: 'plant', enforce: 'pre', transform(code, id) {
    if (!plant || !id.endsWith(`/src/${plant.file}`)) return
    for (const { from, to } of [plant, plant.also ?? []].flat()) {
      if (!code.includes(from)) throw new Error(`The planted bug for ${plant.rule} no longer fits ${plant.file}`)
      code = code.replace(from, () => to)
    }
    planted = true
    return code
  } }
  await build({ logLevel: 'error', plugins: [sow], build: { outDir, emptyOutDir: true } })
  if (!planted) throw new Error(`The planted bug for ${plant.rule} was never built`)
  writeFileSync(`${outDir}/backend.js`, script)
  writeFileSync(`${outDir}/index.html`, readFileSync(`${outDir}/index.html`, 'utf8').replace('<head>', '<head><script src="/backend.js"></script>'))
  return preview({ logLevel: 'error', build: { outDir }, preview: { port, strictPort: true } })
}

/** Runs Bombadil and returns the names of the rules that broke. */
const fuzz = (port, name, parallelism) => new Promise((done, fail) => {
  const args = ['browser', 'fuzz', '--headless', '--width', '1440', '--height', '900', '--parallelism', parallelism, '--time-limit-fuzz', `${seconds}s`, '--time-limit-run', '15s', '--output-path', `${OUT}/${name}.bin`, ...(self ? ['--no-screenshots'] : []), `http://localhost:${port}`, 'tests/fuzz/spec.ts']
  const child = spawn('node_modules/.bin/bombadil', args, { stdio: ['ignore', 'pipe', 'pipe'] })
  let log = ''
  child.stdout.on('data', (d) => (log += d))
  child.stderr.on('data', (d) => (log += d))
  child.on('close', (code) => {
    writeFileSync(`${OUT}/${name}.log`, log)
    const end = log.slice(log.lastIndexOf('Fuzzing finished'))
    // Exit 2 means a rule broke. Runs that ended in an error tested less than they claim to.
    if (![0, 2].includes(code) || !end.startsWith('Fuzzing finished') || /runs? errored/.test(end)) return fail(new Error(`Bombadil did not finish cleanly (exit ${code}). See ${OUT}/${name}.log`))
    const rules = log.slice(log.lastIndexOf('Violated properties'), log.lastIndexOf('Fuzzing finished'))
    done({ line: end.split('\n')[0], broken: code === 2 ? [...rules.matchAll(/^(\w+): ([\d, ]+)$/gm)].map(([, rule, ids]) => ({ rule, ids })) : [] })
  })
})

let ok = true
const servers = []
try {
  if (self) {
    for (const [i, p] of plants.entries()) servers.push(await serve(5210 + i, p)) // One at a time: they share Vite's cache.
    const caught = async (p, name, workers) => (await fuzz(5210 + plants.indexOf(p), name, workers)).broken.some((b) => b.rule === p.rule)
    const first = await Promise.all(plants.map((p) => caught(p, p.rule, 1)))
    // Side by side each gets one worker. One that got away is tried again as hard as a normal run tries.
    for (const [i, p] of plants.entries()) {
      const found = first[i] || (await caught(p, `${p.rule}-again`, 4))
      ok &&= found
      console.log(`${found ? 'caught' : 'MISSED'}  ${p.rule}${first[i] ? '' : ' (second try)'}`)
    }
  } else {
    servers.push(await serve(5210))
    const { line, broken } = await fuzz(5210, 'run', 4)
    ok = broken.length === 0
    console.log(line)
    for (const { rule, ids } of broken) console.log(`BROKEN  ${rule}: run ${ids}\n        npx bombadil browser inspect ${OUT}/run-${ids.split(',')[0]}.bin`)
  }
} catch (e) { ok = false; console.error(e.message) }
await Promise.all(servers.map((v) => v.close()))
process.exit(ok ? 0 : 1)
