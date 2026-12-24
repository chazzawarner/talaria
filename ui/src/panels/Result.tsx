import { Fragment, useEffect, useRef, useState } from 'react'
import { Verdict } from '../design/components'
import { precise, titled } from '../format'
import { endTime, type RunRecord, type Verdict as V } from '../record'
import { signals } from '../signals'
import { useStore } from '../store'
import { naming } from '../units'

/** Passed or Failed beside the run's name. Hover to look, click to keep the details open. */
export function Result({ verdict, record }: { verdict: V; record?: RunRecord }) {
  const [open, setOpen] = useState<'hover' | 'pinned'>()
  const root = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const key = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(undefined)
    const away = (e: PointerEvent) => !root.current!.contains(e.target as Node) && setOpen(undefined)
    addEventListener('keydown', key)
    addEventListener('pointerdown', away)
    return () => { removeEventListener('keydown', key); removeEventListener('pointerdown', away) }
  }, [open])
  return (
    <div className="result" ref={root} onPointerEnter={() => setOpen((o) => o ?? 'hover')} onPointerLeave={() => setOpen((o) => (o === 'hover' ? undefined : o))}>
      <button type="button" aria-expanded={!!open} aria-controls="run-details" onClick={() => setOpen((o) => (o === 'pinned' ? undefined : 'pinned'))}><Verdict of={verdict} /></button>
      {open && <div className="popover" id="run-details" role="region" aria-label="Run Details"><div><Details verdict={verdict} record={record} /></div></div>}
    </div>
  )
}

function Details({ verdict, record: r }: { verdict: V; record?: RunRecord }) {
  const recorded = useStore((s) => s.listing?.runs.find((x) => x.id === s.id)?.created_utc)
  const failed = r?.checks.filter((c) => !c.passed).length ?? 0
  const used = r && !('propellant_used_kg' in r.results) ? signals(r).find((s) => s.key === 'propellant')?.values[0]!.at(-1) : undefined
  const results = Object.entries(r?.results ?? {}).filter(([key]) => key !== 'final_time_s').map(([key, value]) => ({ ...naming(key), value }))
  const flown = r?.time.at(-1)
  const g = r?.guidance
  return <>
    {r?.description && <p>{r.description}</p>}
    <dl>
      <dt>Outcome</dt><dd>{titled(verdict.reason)}</dd>
      {r && <>
        <dt>Checks</dt><dd>{!r.checks.length ? 'None Ran' : failed ? `${failed} of ${r.checks.length} Failed` : `All ${r.checks.length} Passed`}</dd>
        {flown !== undefined && <><dt>Flight Time</dt><dd>{flown.toFixed(2)} s{flown < endTime(r) * 0.99 && `, planned ${endTime(r).toFixed(2)} s`}</dd></>}
        {used !== undefined && <><dt title="Calculated: starting mass minus final recorded mass">Propellant Used</dt><dd>{used.toFixed(1)} kg</dd></>}
        {results.map((x) => <Fragment key={x.key}><dt>{x.label}</dt><dd>{precise(x.value)}{x.unit === '°' ? x.unit : x.unit && ` ${x.unit}`}</dd></Fragment>)}
        {g && <>
          <dt>Guidance</dt><dd>{g.algorithm}, {titled(g.status)}</dd>
          <dt>Solver</dt><dd>{g.solver}, {titled(g.solver_status)}, {g.iterations} iterations</dd>
          {g.message && <><dt>Message</dt><dd>{g.message}</dd></>}
        </>}
        <dt>Physics</dt><dd>{titled(r.physics)}</dd>
      </>}
      {recorded && <><dt>Recorded</dt><dd>{new Date(recorded).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}</dd></>}
    </dl>
  </>
}
