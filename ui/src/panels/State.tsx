import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { reading } from '../format'
import type { RunRecord } from '../record'
import { partColor, valueAt, type Signal } from '../signals'
import { hover } from '../store'

const shown = (s: Signal, part: number, k: number) => {
  const v = valueAt(s, part, k)
  return v === undefined ? 'Ended' : s.unit === 'yes = 1' ? (v ? 'Yes' : 'No') : reading(v)
}

/** What a panel's tooltip shows. It belongs to one run and one arrangement of the panel: when either
 *  changes under a pointer that stays still, what it described is no longer there. */
export function useTip<T extends object>(record: RunRecord, panel: RefObject<HTMLElement | null>) {
  const [tip, setTip] = useState<{ record: RunRecord; of: T }>()
  useEffect(() => {
    if (!panel.current) return
    const ro = new ResizeObserver(() => { hover(undefined); setTip(undefined) })
    ro.observe(panel.current)
    return () => ro.disconnect()
  }, [panel, record])
  return [tip?.record === record ? tip.of : undefined, (of?: T) => setTip(of && { record, of })] as const
}

/** A signal with many parts, such as twelve thrusters, takes several rows. In one the card ran past the panel. */
const split = (s: Signal): Signal[] => (s.parts.length <= 4 ? [s] : Array.from({ length: Math.ceil(s.parts.length / 4) }, (_, i) => {
  const four = [i * 4, i * 4 + 4] as const
  return { ...s, key: `${s.key} ${i}`, parts: s.parts.slice(...four), values: s.values.slice(...four) }
}))

/** What the given signals read at one row, beside the pointer. */
export function State({ all: given, time, k, x, y }: { all: Signal[]; time: number[]; k: number; x: number; y: number }) {
  const card = useRef<HTMLDivElement>(null)
  // Beside the pointer on whichever side has room, and never past the panel's edge.
  useLayoutEffect(() => {
    const el = card.current!
    const panel = el.offsetParent
    if (!panel) return // Another tab has just covered this panel.
    const right = x + 18
    const left = right + el.offsetWidth + 8 <= panel.clientWidth ? right : x - 18 - el.offsetWidth
    el.style.left = `${Math.max(8, left)}px`
    el.style.top = `${Math.max(8, Math.min(y + 14, panel.clientHeight - el.offsetHeight - 8))}px`
  })
  const all = given.flatMap(split)
  const parts = Math.max(...all.map((s) => s.parts.length))
  // Signals whose parts have the same names share one heading: East means nothing for a turn about a body axis.
  const names = (s: Signal) => (s.parts.length > 1 ? s.parts.join() : '')
  const groups = [...new Set(all.map(names))].sort((a, b) => Number(!a) - Number(!b)).map((n) => [n, all.filter((s) => names(s) === n)] as const)
  return (
    <div className="state" role="status" aria-label="State" ref={card}>
      <strong className="num">{time[k]!.toFixed(2)} s</strong>
      <table>
        {groups.map(([heading, group]) => (
          <tbody key={heading}>
            {heading && <tr><td />{group[0]!.parts.map((n, i) => <th key={n}><i className="key" style={{ background: `var(--${partColor(group[0]!, i)})` }} />{n}</th>)}</tr>}
            {group.map((s) => (
              <tr key={s.key}>
                <th scope="row">{s.label}</th>
                {s.parts.map((p, i) => <td className="num" key={p} colSpan={i === s.parts.length - 1 ? parts - i : 1}>{shown(s, i, k)}</td>)}
                <td className="dim">{s.unit !== 'yes = 1' && s.unit}</td>
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  )
}
