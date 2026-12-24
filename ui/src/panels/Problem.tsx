import katex from 'katex'
import { useMemo } from 'react'
import { Empty } from '../design/components'
import { useDescription } from '../describe'
import { quantity } from '../format'
import type { RunRecord } from '../record'
import { naming } from '../units'

/** MathML, which both WebKit and Chromium draw themselves, so no fonts are shipped. */
function Maths({ of, block }: { of: string; block?: boolean }) {
  const html = useMemo(() => katex.renderToString(of, { output: 'mathml', displayMode: block, throwOnError: false }), [of, block])
  return <span className="maths" dangerouslySetInnerHTML={{ __html: html }} />
}

/** What the run was asked to do, in the library's own words. */
export function Problem({ record: r }: { record: RunRecord }) {
  const { is, error } = useDescription(r)
  if (error) return <Empty title="Could Not Describe This Run">{error}</Empty>
  if (!is) return null
  if (!is.goal) return <Empty title="No Description">This kind of problem does not describe itself yet.</Empty>
  return (
    <div className="scroll about">
      <p>{is.goal}</p>
      <dl className="equations">
        {is.equations.map((e) => <div key={e.name}><dt>{e.name}</dt><dd><Maths of={e.latex} block /></dd></div>)}
      </dl>
      <table className="data" aria-label="Symbols">
        <tbody>
          {is.symbols.map((s) => (
            <tr key={s.latex + s.path} title={s.path}>
              <td><Maths of={s.latex} /></td>
              <td>{s.meaning}</td>
              <td className="num">{quantity(s.value, naming(s.path.split('.').at(-1)!).unit)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>Compared With</h3>
      <ul>{is.evidence.map((e) => <li key={e}>{e}</li>)}</ul>
    </div>
  )
}
