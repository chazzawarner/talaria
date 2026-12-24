import { Empty } from '../design/components'
import { Icon } from '../design/Icon'
import { precise, titled } from '../format'
import type { Check, RunRecord } from '../record'

/** Check names read "group: what". */
const group = (c: Check) => (c.name.includes(': ') ? c.name.slice(0, c.name.indexOf(': ')) : 'other')
const rest = (c: Check) => (c.name.includes(': ') ? c.name.slice(c.name.indexOf(': ') + 2) : c.name)

const Row = ({ check: c, full }: { check: Check; full?: boolean }) => (
  <tr className={c.passed ? '' : 'fail'}>
    <td className="mark"><Icon name={c.passed ? 'tick' : 'cross'} /></td>
    <td>{titled(full ? c.name : rest(c))}</td>
    <td className="num">{precise(c.value)}</td>
    <td className="num">≤ {precise(c.limit)} {c.unit}</td>
  </tr>
)

export function Checks({ record: r }: { record: RunRecord }) {
  const failed = r.checks.filter((c) => !c.passed)
  const groups = [...new Set(r.checks.map(group))]
  return (
    <div className="scroll">
      {r.checks.length === 0 ? (
        <div className="none"><Empty title="No Checks Ran">Nothing shows that this run is sound, so it counts as failed.</Empty></div>
      ) : (
        <table className="data" aria-label="Checks">
          <tbody>{failed.map((c) => <Row key={c.name} check={c} full />)}</tbody>
          {groups.map((name) => {
            const passed = r.checks.filter((c) => group(c) === name && c.passed)
            return passed.length > 0 && (
              <tbody key={name}>
                <tr><th colSpan={4}>{titled(name)}</th></tr>
                {passed.map((c) => <Row key={c.name} check={c} />)}
              </tbody>
            )
          })}
        </table>
      )}
    </div>
  )
}
