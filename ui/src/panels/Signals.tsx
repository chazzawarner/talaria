import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent } from 'react'
import uPlot from 'uplot'
import 'uplot/dist/uPlot.min.css'
import { Empty, Readout, Tag } from '../design/components'
import { token, useTheme } from '../design/theme'
import { reading, ticks } from '../format'
import { endTime, type RunRecord } from '../record'
import { partColor, signals, valueAt, type Signal } from '../signals'
import { hover, nearest, seek, useStore } from '../store'
import { State, useTip } from './State'

/** As many time marks as fit without touching. The axis and every plot use the same number. */
const marks = (width: number) => Math.max(2, Math.min(8, Math.floor(width / 60)))
const px = (name: string) => parseFloat(token(name))

export function Signals({ record, choice, onChoice }: { record: RunRecord; choice: Record<string, boolean>; onChoice: (c: Record<string, boolean>) => void }) {
  const all = useMemo(() => signals(record), [record])
  const shown = all.filter((s) => choice[s.key] ?? s.shown)
  const end = endTime(record)
  const last = record.time.at(-1)
  const body = useRef<HTMLDivElement>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [tip, setTip] = useTip<{ signal: Signal; k: number; x: number; y: number }>(record, body)
  useLayoutEffect(() => {
    const measure = () => setWidth(scroller.current?.clientWidth ?? 0)
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(scroller.current!)
    return () => ro.disconnect()
  }, [])
  const left = px('signal-label') + px('signal-axis')
  const plotWidth = Math.max(1, width - left - px('signal-end'))
  const x = (t: number) => left + (end ? t / end : 0) * plotWidth

  const move = (e: PointerEvent) => {
    if (last === undefined) return
    const box = body.current!.getBoundingClientRect()
    const at = e.clientX - box.left
    const row = nearest(record.time, ((at - left) / plotWidth) * end)
    const key = (e.target as HTMLElement).closest<HTMLElement>('.plot')?.dataset.signal
    const signal = at >= left ? shown.find((s) => s.key === key) : undefined
    hover(signal && row)
    setTip(signal && { signal, k: row, x: at, y: e.clientY - box.top })
    if (e.type === 'pointerdown') {
      if (at < px('signal-label')) return
      e.currentTarget.setPointerCapture(e.pointerId)
    } else if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
    seek(row)
  }
  const leave = () => { hover(undefined); setTip(undefined) }
  const toggle = (s: Signal) => onChoice({ ...choice, [s.key]: !(choice[s.key] ?? s.shown) })

  return (
    <div className="signals" ref={body} onPointerDown={move} onPointerMove={move} onPointerLeave={leave} style={{ '--signal-count': Math.max(1, shown.length) } as CSSProperties}>
      {last !== undefined && <div className="axis">{width > 0 && end > 0 && ticks(end, marks(plotWidth)).map((v) => <span key={v} className={`tick ${v === 0 ? 'zero' : ''}`} style={{ left: x(v) }}>{v}{v === 0 && ' s'}</span>)}</div>}
      <div className="strips" ref={scroller} onScroll={leave}>
        {last === undefined ? <Empty title="No Signals Recorded" />
          : shown.length === 0 ? <Empty title="No Signals Shown">Choose some below.</Empty>
          : width > 0 && shown.map((s) => <Strip key={s.key} signal={s} record={record} width={width} end={end} />)}
      </div>
      {last !== undefined && last < end * 0.99 && <div className="after" style={{ left: x(last), width: x(end) - x(last) }}><span>No Data</span></div>}
      {last !== undefined && <Playhead record={record} x={x} />}
      {tip && <State all={[tip.signal]} time={record.time} k={tip.k} x={tip.x} y={tip.y} />}
      {all.length > 0 && (
        <div className="picker" role="group" aria-label="Signals shown" onPointerDown={(e) => e.stopPropagation()}>
          {all.map((s) => <button type="button" key={s.key} aria-pressed={choice[s.key] ?? s.shown} onClick={() => toggle(s)}>{s.label}</button>)}
        </div>
      )}
    </div>
  )
}

/** One element crossing the time axis and every plot, so they cannot disagree. */
function Playhead({ record, x }: { record: RunRecord; x: (t: number) => number }) {
  const k = useStore((s) => s.k)
  const over = useStore((s) => s.hover)
  return <>
    {over !== undefined && over < record.time.length && <div className="playhead ghost" style={{ transform: `translateX(${x(record.time[over]!)}px)` }} />}
    <div className="playhead" data-testid="playhead" data-time={record.time[k]} style={{ transform: `translateX(${x(record.time[k]!)}px)` }} />
  </>
}

function Strip({ signal: s, record, width, end }: { signal: Signal; record: RunRecord; width: number; end: number }) {
  const k = useStore((st) => st.k)
  const theme = useTheme()
  const host = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = host.current!
    const plot = new uPlot(options(s, end, el.clientWidth, el.clientHeight), data(s, record.time), el)
    const ro = new ResizeObserver(() => el.clientHeight && plot.setSize({ width: el.clientWidth, height: el.clientHeight }))
    ro.observe(el)
    return () => { ro.disconnect(); plot.destroy() }
  }, [s, record, end, theme, width])
  return (
    <section className="strip" aria-label={s.label}>
      <div className="label">
        <strong title={[s.derived ?? s.note, s.under ? `The wide band is the ${s.underLabel}` : s.planned && 'The dots are the plan'].filter(Boolean).join('. ') || undefined}>{s.label}</strong> <span className="dim">{s.unit}</span>
        <Readout rows={s.parts.map((part, i) => { const name = s.parts.length > 1 ? part : s.derived ? <Tag title={s.derived}>Calculated</Tag> : ''; const v = valueAt(s, i, k); return { name, color: s.parts.length > 1 ? partColor(s, i) : undefined, value: v === undefined ? 'Ended' : reading(v) } })} />
      </div>
      <div className="plot" data-signal={s.key} ref={host} />
    </section>
  )
}

/** A held signal's last row only marks the end, so the value before it is drawn up to there. */
const drawn = (s: Signal, v: number[]) => (s.held && v.length > 1 ? [...v.slice(0, -1), v[v.length - 2]!] : v)

const data = (s: Signal, time: number[]): uPlot.AlignedData =>
  [time, ...(s.under ?? []).map((v) => drawn(s, v)), ...s.values.map((v) => drawn(s, v))] as uPlot.AlignedData

function options(s: Signal, end: number, width: number, height: number): uPlot.Options {
  const paths = s.held ? uPlot.paths.stepped!({ align: 1 }) : uPlot.paths.linear!()
  const line = (i: number, band: boolean): uPlot.Series => ({
    stroke: token(partColor(s, i)) + (band ? '48' : ''), width: band ? 6 : 1.75, points: { show: false }, paths,
  })
  const grid = { stroke: token('grid'), width: 1 }
  const font = `${token('text-s')} ${token('font-ui')}`
  return {
    width, height, legend: { show: false }, cursor: { show: false }, padding: [8, px('signal-end'), 6, 0],
    scales: {
      x: { time: false, range: [0, end] },
      y: { range: (_u, lo, hi) => {
        const at = [...(s.limits ?? []).map((l) => l.value), ...(s.planned?.values.flat() ?? [])]
        const [a, b] = [Math.min(lo, ...at), Math.max(hi, ...at)]
        const pad = (b - a) * (s.limits ? 0.14 : 0.08) || Math.abs(a) * 0.1 || 1
        return [a - pad, b + pad]
      } },
    },
    axes: [
      { size: 0, grid, ticks: { show: false }, splits: () => ticks(end, marks(width - px('signal-axis') - px('signal-end'))), values: (_u, v) => v.map(() => '') },
      { size: px('signal-axis'), grid, ticks: { show: false }, stroke: token('text-dim'), font, gap: 6, space: 26, values: (_u, v) => v.map((n) => (Math.abs(n) >= 1e4 ? `${n / 1e3}k` : String(n))) },
    ],
    series: [{}, ...(s.under ?? []).map((_, i) => line(i, true)), ...s.values.map((_, i) => line(i, false))],
    hooks: {
      drawAxes: [(u) => {
        const c = u.ctx
        c.save()
        s.planned?.values.forEach((v, part) => {
          c.fillStyle = token(partColor(s, part)) + '80'
          s.planned!.time.forEach((t, i) => { c.beginPath(); c.arc(u.valToPos(t, 'x', true), u.valToPos(v[i]!, 'y', true), 3 * devicePixelRatio, 0, 2 * Math.PI); c.fill() })
        })
        c.strokeStyle = c.fillStyle = token('text-dim')
        c.font = `${12 * devicePixelRatio}px ${token('font-ui')}`
        c.lineWidth = devicePixelRatio
        c.textAlign = 'left'
        for (const l of s.limits ?? []) {
          const y = u.valToPos(l.value, 'y', true)
          c.setLineDash([6 * devicePixelRatio, 4 * devicePixelRatio])
          c.beginPath(); c.moveTo(u.bbox.left, y); c.lineTo(u.bbox.left + u.bbox.width, y); c.stroke()
          c.textBaseline = l.label === 'Min' ? 'top' : 'bottom'
          c.fillText(`${l.label} ${Number(l.value.toPrecision(4))}`, u.bbox.left + 6 * devicePixelRatio, y + (l.label === 'Min' ? 3 : -2) * devicePixelRatio)
        }
        c.restore()
      }],
    },
  }
}
