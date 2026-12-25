import { create } from 'zustand'
import { api } from './api'
import type { Listing } from './bindings/Listing'
import { parseCampaign, type Campaign } from './campaign'
import { events } from './events'
import { endTime, parseRecord, type RunRecord } from './record'
import type { Changes, Value } from './settings'

/** What the new-run window holds, kept so the next "what if" starts from the last one. */
type Draft = { scenario?: string; guidance?: string; name?: string; edits: Record<string, Value> }

type State = {
  listing?: Listing
  listError?: string
  /** The open run, or why it could not be opened. Never both. */
  id?: string
  record?: RunRecord
  openError?: string
  /** The open campaign, shown in place of a run. */
  campaign?: Campaign
  /** Why one of its runs could not be flown again. */
  memberError?: string
  /** The recorded row every panel shows. The only notion of "now" in the interface. */
  k: number
  /** The row under the pointer, marked in every panel. It never changes what is open at `k`. */
  hover?: number
  playing: boolean
  /** Simulated seconds shown per real second, or AUTO. */
  speed: number
  /** The new-run window. */
  composing: boolean
  draft: Draft
  sidebar: boolean
  /** The one panel on screen that lists what failed. */
  failuresIn?: string
  job: { state: 'idle' } | { state: 'running'; scenario: string; since: number } | { state: 'broken'; scenario: string; output: string }
}
const SIDEBAR = 'talaria.sidebar'
export const useStore = create<State>(() => ({ k: 0, playing: false, speed: 1, composing: false, draft: { edits: {} }, sidebar: localStorage.getItem(SIDEBAR) !== 'hidden', job: { state: 'idle' } }))
const { getState: get, setState: set } = useStore

export function toggleSidebar() {
  const sidebar = !get().sidebar
  localStorage.setItem(SIDEBAR, sidebar ? 'shown' : 'hidden')
  set({ sidebar })
}
export const compose = (composing: boolean) => set({ composing })
export const draft = (change: Partial<Draft>) => set({ draft: { ...get().draft, ...change } })
export const edit = (path: string, value: Value) => draft({ edits: { ...get().draft.edits, [path]: value } })

let opening = 0
/** The run last asked for, which may still be loading. */
let asked: string | undefined
async function show(id: string | undefined, read: () => Promise<string>) {
  const mine = ++opening
  asked = id
  let next: Partial<State>
  try {
    next = { id, record: parseRecord(await read()), openError: undefined }
  } catch (e) {
    next = { id, record: undefined, openError: e instanceof Error ? e.message : String(e) }
  }
  if (mine === opening) set({ ...next, speed: speedFor(get().record, next.record, get().speed), campaign: undefined, memberError: undefined, k: 0, hover: undefined, playing: false })
}
/** Shows recorded rows at a steady rate, so it slows down where the run was recorded more finely. */
export const AUTO = 0
const ROWS_PER_S = 60
/** Whether some of a run was recorded much more finely than the rest, with rows enough to be worth watching at that rate. */
const uneven = (t: number[]) => { if (t.length < 20 * ROWS_PER_S) return false; const gaps = t.slice(1).map((v, i) => v - t[i]!).filter((d) => d > 0).sort((a, b) => a - b); return gaps.length > 1 && gaps[Math.floor(gaps.length * 0.95)]! > 4 * gaps[Math.floor(gaps.length * 0.05)]! }
/** An orbit takes an hour and a half, so it starts at a speed that shows it within a minute. Between runs of
 *  a like length the chosen speed stays. */
const usual = (r?: RunRecord) => (r && endTime(r) > 300 ? uneven(r.time) ? AUTO : (SPEEDS.find((s) => endTime(r) / s <= 60) ?? SPEEDS.at(-1)!) : 1)
export const speedFor = (before: RunRecord | undefined, now: RunRecord | undefined, speed: number) => (!now || usual(before) === usual(now) ? speed : usual(now))

export const openRun = (id: string) => show(id, () => api.open(id))
/** Nothing changes until a file is chosen, so cancelling leaves a run that is still loading alone. */
export async function pickRun() {
  const file = await api.pick().catch((e: unknown) => ({ error: e }))
  if (file !== null) await show(undefined, async () => { if (typeof file !== 'string') throw file.error; return file })
}

export async function openCampaign(id: string) {
  const mine = ++opening
  asked = undefined
  let next: Partial<State>
  try {
    next = { campaign: parseCampaign(await api.campaign(id)), openError: undefined }
  } catch (e) {
    next = { campaign: undefined, openError: e instanceof Error ? e.message : String(e) }
  }
  if (mine === opening) set({ ...next, id, record: undefined, memberError: undefined, k: 0, hover: undefined, playing: false })
}

/** Flies one run of the open campaign again, on its own, and opens its record. */
export async function openMember(index: number) {
  const { id, campaign, job } = get()
  if (!id || !campaign || job.state === 'running') return
  const mine = opening
  set({ job: { state: 'running', scenario: `${campaign.name}, run ${index}`, since: Date.now() }, memberError: undefined })
  let problem: string | undefined
  try {
    const done = await api.member(id, index)
    // Someone who has opened something else meanwhile keeps it.
    if (done.id && mine === opening) await openRun(done.id)
    if (!done.id) problem = done.output
  } catch (e) {
    problem = String(e)
  }
  set({ job: { state: 'idle' }, ...(get().campaign === campaign && { memberError: problem }) })
  await refresh()
}

let listings = 0
/** An answer asked for earlier never replaces a later one. */
async function relist() {
  const mine = ++listings
  const listing = await api.list()
  if (mine !== listings) return
  set({ listing, listError: undefined })
  return listing
}

export async function refresh() {
  try {
    const before = get().listing
    const listing = await relist()
    // The command line may have recorded the open run again.
    const stamp = (l?: Listing) => l?.runs.find((r) => r.id === asked)?.created_utc
    if (before && listing && asked && stamp(before) !== stamp(listing)) await openRun(asked)
  } catch (e) {
    set({ listError: String(e) })
  }
}

/** Opens the newest run, unless the person has already asked for one. */
export async function begin() {
  await refresh()
  const newest = get().listing?.runs[0]
  if (!opening && newest) await openRun(newest.id)
}

/** When nothing is recorded, the run on screen is still the last one. The window that says so is opened
 *  again if it was closed meanwhile, so the old verdict is not taken for the new run's. */
export async function runScenario(scenario: string, guidance: string | null, changes: Changes = {}) {
  if (get().job.state === 'running') return
  set({ job: { state: 'running', scenario, since: Date.now() } })
  try {
    const { id, output } = await api.run(scenario, guidance, changes)
    set(id ? { job: { state: 'idle' } } : { job: { state: 'broken', scenario, output }, composing: true })
    if (id) {
      await openRun(id)
      set({ composing: false })
      await relist()
    }
  } catch (e) {
    set({ job: { state: 'broken', scenario, output: String(e) }, composing: true })
  }
}

export const hover = (row?: number) => { if (get().hover !== row) set({ hover: row }) }

export function seek(k: number) {
  const n = get().record?.time.length ?? 0
  if (n) set({ k: Math.max(0, Math.min(n - 1, Math.round(k))) })
}

/** The recorded row nearest to a time. Nothing between rows is ever shown. */
export function nearest(time: number[], t: number): number {
  let lo = 0
  let hi = time.length - 1
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (time[mid]! < t) lo = mid + 1
    else hi = mid
  }
  return lo > 0 && t - time[lo - 1]! < time[lo]! - t ? lo - 1 : lo
}

export const SPEEDS = [0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 100, 300, 1000]
export const setSpeed = (speed: number) => set({ speed })
export const changeSpeed = (by: 1 | -1) =>
  set({ speed: get().speed === AUTO ? 1 : SPEEDS[Math.max(0, Math.min(SPEEDS.length - 1, SPEEDS.indexOf(get().speed) + by))]! })

export function jumpEvent(by: 1 | -1) {
  const { record, k } = get()
  if (!record) return
  const rows = events(record).flatMap((e) => (e.row === undefined ? [] : [e.row])).sort((a, b) => a - b)
  const to = by > 0 ? rows.find((r) => r > k) : rows.findLast((r) => r < k)
  seek(to ?? (by > 0 ? record.time.length - 1 : 0))
}

export function togglePlay() {
  const { record, playing, k } = get()
  if (!record?.time.length) return
  if (playing) return set({ playing: false })
  if (k >= record.time.length - 1) set({ k: 0 })
  set({ playing: true })
  let last = performance.now()
  let t = record.time[get().k]!
  let expected = get().k
  let row = expected
  const frame = (now: number) => {
    const s = get()
    if (!s.playing || s.record !== record) return
    if (s.k !== expected) t = record.time[s.k]! // Someone moved the time during playback.
    if (s.speed === AUTO) {
      row = (s.k === expected ? row : s.k) + ((now - last) / 1000) * ROWS_PER_S
      expected = Math.min(record.time.length - 1, Math.floor(row))
      t = record.time[expected]!
    } else {
      t += ((now - last) / 1000) * s.speed
      expected = nearest(record.time, t)
      row = expected
    }
    last = now
    const ended = expected >= record.time.length - 1
    set({ k: expected, playing: !ended })
    if (!ended) requestAnimationFrame(frame)
  }
  requestAnimationFrame(frame)
}
