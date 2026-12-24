import katex from 'katex'
import { useEffect, useMemo, useState } from 'react'
import { Empty } from '../design/components'
import { ROLES, type Role, useDescription } from '../describe'
import { quantity, titled } from '../format'
import { drawingOf } from '../problem'
import type { RunRecord } from '../record'
import { naming } from '../units'
import { ProblemScene } from './ProblemScene'

/** MathML, which both WebKit and Chromium draw themselves, so no fonts are shipped. */
function Maths({ of, block }: { of: string; block?: boolean }) {
  const html = useMemo(() => katex.renderToString(of, { output: 'mathml', displayMode: block, throwOnError: false }), [of, block])
  return <span className="maths" dangerouslySetInnerHTML={{ __html: html }} />
}

/** The problem in the standard form: a cost, what may be chosen, and what it is subject to, over what is given.
 *  Choosing a line marks its symbols and what it is in the drawing. Choosing a symbol marks its lines. */
export function Problem({ record: r }: { record: RunRecord }) {
  const { is, error } = useDescription(r)
  const drawing = useMemo(() => drawingOf(r), [r])
  const [chosen, setChosen] = useState<{ line?: number; symbol?: string }>({})
  useEffect(() => setChosen({}), [r])
  if (error) return <Empty title="Could Not Describe This Run">{error}</Empty>
  if (!is) return null
  if (!is.equations.length) return <Empty title="No Description" />
  const uses = chosen.line === undefined ? (chosen.symbol ? [chosen.symbol] : []) : is.equations[chosen.line]!.uses
  const lit = is.symbols.filter((s) => uses.includes(s.latex)).map((s) => s.path)
  const lines = is.equations.map((e, i) => ({ ...e, i, on: i === chosen.line || (!!chosen.symbol && e.uses.includes(chosen.symbol)) }))
  const optimises = lines.some((e) => e.role === 'minimise')
  return (
    <div className="page">
      <div className="posed">
        {drawing && <div className="drawing"><ProblemScene of={drawing} lit={lit} /></div>}
        <div className="scroll">
          <div className="equations">
            {(Object.keys(ROLES) as Role[]).map((role) => {
              const of = lines.filter((e) => e.role === role)
              return of.length > 0 && (
                <section key={role} aria-label={ROLES[role]}>
                  {role === 'dynamics' && optimises && <h2>Subject To</h2>}
                  <h3>{ROLES[role]}</h3>
                  <div>{of.map((e) => (
                    <button type="button" key={e.i} className={`line ${e.on ? 'on' : ''}`} aria-pressed={e.i === chosen.line} onClick={() => setChosen(e.i === chosen.line ? {} : { line: e.i })}>
                      <Maths of={e.latex} block /><span className="dim">{titled(e.name)}</span>
                    </button>
                  ))}</div>
                </section>
              )
            })}
          </div>
          <table className="data given" aria-label="Given">
            <caption>Given</caption>
            <tbody>
              {is.symbols.map((s) => (
                <tr key={s.path} title={s.path} className={uses.includes(s.latex) ? 'on' : ''} onClick={() => setChosen(chosen.symbol === s.latex ? {} : { symbol: s.latex })}>
                  <td><Maths of={s.latex} /></td>
                  <td><button type="button" aria-pressed={chosen.symbol === s.latex}>{titled(s.meaning)}</button></td>
                  <td className="num">{quantity(s.value, naming(s.path.split('.').at(-1)!).unit)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
