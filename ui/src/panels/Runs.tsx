import { Button, Empty, Verdict } from '../design/components'
import { titled } from '../format'
import { judge } from '../record'
import { compose, openCampaign, openRun, useStore } from '../store'

const when = (utc: string | null) =>
  utc && new Date(utc).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).replace(/\s/g, '\u00a0') // Breaks before the date, never inside it.

export function Runs() {
  const listing = useStore((s) => s.listing)
  const error = useStore((s) => s.listError)
  const open = useStore((s) => s.id)
  return (
    <aside className="sidebar" id="runs">
      <div className="sidebar-head"><h2>Runs</h2><Button onClick={() => compose(true)}>New Run</Button></div>
      {error && <Empty fail title="Could Not List Runs">{error}</Empty>}
      {listing?.runs.length === 0 && <Empty title="No Runs Yet">Each run you record is kept here to reopen.</Empty>}
      <ul aria-label="Recorded runs">
        {listing?.runs.map((r) => {
          const verdict = judge({ outcome: r.outcome, passed: r.passed, total: r.checks_total, failed: r.checks_failed, error: r.error })
          return (
            <li key={r.id}>
              <button type="button" className="run" aria-current={r.id === open} title={[r.description, r.id].filter(Boolean).join('\n')} onClick={() => openRun(r.id)}>
                <span className="run-name">{r.name}</span>
                <span className="dim">{[r.problem ? titled(r.problem) : r.algorithm, when(r.created_utc)].filter(Boolean).join(', ')}</span>
                {!verdict.passed && r.id !== open && <Verdict of={verdict} quiet />}
              </button>
            </li>
          )
        })}
      </ul>
      {!!listing?.campaigns.length && <>
        <div className="sidebar-head"><h2>Campaigns</h2></div>
        <ul aria-label="Recorded campaigns">
          {listing.campaigns.map((c) => (
            <li key={c.id}>
              <button type="button" className="run" aria-current={c.id === open} title={c.id} onClick={() => openCampaign(c.id)}>
                <span className="run-name">{c.name}</span>
                <span className="dim">{c.error ? 'Unreadable' : `${c.passed} of ${c.runs} Passed`}</span>
              </button>
            </li>
          ))}
        </ul>
      </>}
    </aside>
  )
}
