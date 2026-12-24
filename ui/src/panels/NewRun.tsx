import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { api } from '../api'
import { Button, NumberInput, Select, TextInput } from '../design/components'
import { blank, changes, chosen, partProblem, problem, same, settings, written, type ScenarioFile, type Setting, type Value, type Vector } from '../settings'
import { compose, draft, edit, runScenario, useStore } from '../store'

type Loaded = { scenario: string; file?: ScenarioFile; error?: string }

/** Opened from the sidebar and from File, New Run. */
export function NewRun() {
  const scenarios = useStore((s) => s.listing?.scenarios) ?? []
  const job = useStore((s) => s.job)
  const { scenario: picked, guidance, name, edits } = useStore((s) => s.draft)
  const [loaded, setLoaded] = useState<Loaded>()
  const [wrong, setWrong] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => dialog.current!.showModal(), [])
  const scenario = picked && scenarios.includes(picked) ? picked : scenarios[0]
  useEffect(() => {
    if (!scenario) return
    let current = true
    api.scenario(scenario).then((file) => current && setLoaded({ scenario, file }), (e) => current && setLoaded({ scenario, error: String(e) }))
    return () => { current = false }
  }, [scenario])

  const now = loaded?.scenario === scenario ? loaded : undefined
  const file = now?.file
  const algorithm = guidance ?? file?.files.scenario.guidance?.algorithm ?? ''
  const all = useMemo(() => (file ? settings(file, algorithm) : []), [file, algorithm])
  const plan = file && changes(file, all, edits, name)
  const choice = file?.algorithms ?? []
  const running = job.state === 'running'
  const run = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const bad = e.currentTarget.querySelector<HTMLInputElement>('input:invalid')
    setWrong(bad ? `${bad.getAttribute('aria-label') ?? 'Run Name'}: ${bad.validity.customError ? bad.validationMessage : 'enter a number'}` : '')
    if (bad) bad.focus()
    else if (scenario && plan) void runScenario(scenario, choice.length ? algorithm : null, plan.send)
  }
  return (
    <dialog ref={dialog} className="new-run" aria-labelledby="new-run" onClose={() => compose(false)}>
      <form noValidate onSubmit={run} onChange={() => setWrong('')}>
        <h2 id="new-run">New Run</h2>
        <div className="run-head">
          <Select label="Scenario" value={scenario ?? ''} onChange={(s) => draft({ scenario: s, guidance: undefined, name: undefined, edits: {} })} options={scenarios.map((s) => ({ value: s, label: s.replace(/\.ya?ml$/, '') }))} />
          {choice.length > 0 && <Select label="Guidance" value={algorithm} onChange={(g) => draft({ guidance: g })} options={choice.map((n) => ({ value: n, label: n }))} />}
          <TextInput label="Run Name" value={plan?.name ?? ''} onChange={(n) => draft({ name: n })} problem={plan && !/^[a-z0-9_]+$/.test(plan.name) ? 'use lowercase letters, digits and underscores' : ''} />
        </div>
        <div className="settings">
          {now?.error && <><strong className="broken" role="alert">Could not read {scenario}</strong><pre className="log">{now.error}</pre></>}
          {[...new Set(all.map((s) => s.group))].map((group) => (
            <div key={group} role="group" aria-label={group}>
              <h3>{group}</h3>
              {all.filter((s) => s.group === group).map((s) => <Row key={s.path} setting={s} value={edits[s.path] ?? (s.path in edits ? null : s.was)} />)}
            </div>
          ))}
        </div>
        {job.state === 'broken' && <><strong className="broken" role="alert">Nothing was recorded for {job.scenario}</strong><pre className="log">{job.output}</pre></>}
        <div className="actions">
          <span className="problem" role="alert">{wrong}</span>
          <Button onClick={() => dialog.current!.close()}>Close</Button>
          <Button kind="primary" type="submit" disabled={running || !plan}>{running ? <Elapsed since={job.since} /> : 'Run Scenario'}</Button>
        </div>
      </form>
    </dialog>
  )
}

function Row({ setting: s, value }: { setting: Setting; value: Value }) {
  const set = (v: Value) => edit(s.path, v)
  const changed = !same(value, s.was)
  const at = s.kind === 'choice' ? chosen(s.options, value) : 0
  const fields = s.kind === 'choice' ? s.options[at]!.fields : [s]
  const original = written(s.was, s.unit)
  return (
    <div className={`setting ${changed ? 'changed' : ''}`} title={s.path}>
      {s.kind === 'choice'
        ? <select aria-label={s.label} value={at} onChange={(e) => { const i = Number(e.target.value); set(i === chosen(s.options, s.was) ? s.was : blank(s.options[i]!)) }}>{s.options.map((o, i) => <option key={o.label} value={i}>{o.label}</option>)}</select>
        : <span>{s.label}</span>}
      <div className="parts">
        {fields.flatMap((f) => {
          const inside = s.kind === 'choice'
          const v = (inside ? (value as Record<string, Value>)[f.key] : value) as number | null | Vector
          const put = (n: number | null | Vector) => set(inside ? { ...(value as Record<string, number | null | Vector>), [f.key]: n } : n)
          if (f.kind === 'number') return <NumberInput key={f.key} label={f.label} value={v as number | null} onChange={put} placeholder={f.limits.optional ? 'None' : undefined} problem={problem(v as number | null, f.limits)} />
          return f.parts.map((part, i) => <NumberInput key={f.key + part} label={`${f.label} ${part}`} prefix={part} placeholder={f.optional || f.limits[i]!.optional ? 'None' : undefined} value={(v as Vector | null)?.[i] ?? null} onChange={(n) => { const next = ((v as Vector | null) ?? f.parts.map(() => null)).with(i, n); put(f.optional && next.every((x) => x === null) ? null : next) }} problem={partProblem(v as Vector | null, i, f)} />)
        })}
        <span>{fields[0]!.unit}</span>
      </div>
      {changed && <button type="button" className="reset" aria-label={`Reset ${s.label} to ${original}`} title={`Reset to ${original}`} onClick={() => set(s.was)}>Reset</button>}
    </div>
  )
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 500); return () => clearInterval(id) }, [])
  return <>Running, {Math.max(0, Math.round((now - since) / 1000))} s</>
}
