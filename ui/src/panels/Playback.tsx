import { useLayoutEffect, useMemo, useRef, useState, type PointerEvent } from 'react'
import { Icon } from '../design/Icon'
import { events } from '../events'
import { endTime, type RunRecord } from '../record'
import { AUTO, jumpEvent, nearest, seek, setSpeed, SPEEDS, togglePlay, useStore } from '../store'

/** The one clock. It sits outside the panels because it drives all of them, whichever are open. */
export function Playback({ record }: { record: RunRecord }) {
  const k = useStore((s) => s.k)
  const playing = useStore((s) => s.playing)
  const speed = useStore((s) => s.speed)
  const track = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const measure = () => setWidth(track.current!.clientWidth)
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(track.current!)
    return () => ro.disconnect()
  }, [])
  const end = endTime(record)
  const n = record.time.length
  const t = record.time[k]!
  const x = (time: number) => (end ? time / end : 0) * width
  const scrub = (e: PointerEvent) => {
    if (e.type === 'pointerdown') e.currentTarget.setPointerCapture(e.pointerId)
    else if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
    seek(nearest(record.time, ((e.clientX - track.current!.getBoundingClientRect().left) / width) * end))
  }
  return (
    <footer className="playback">
      <button type="button" className="icon" onClick={() => jumpEvent(-1)} aria-label="Previous Event" title="Previous Event"><Icon name="step-back" /></button>
      <button type="button" className="icon" onClick={togglePlay} aria-label={playing ? 'Pause' : 'Play'} title={playing ? 'Pause' : 'Play'}><Icon name={playing ? 'pause' : 'play'} /></button>
      <button type="button" className="icon" onClick={() => jumpEvent(1)} aria-label="Next Event" title="Next Event"><Icon name="step-forward" /></button>
      <select aria-label="Playback Speed" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
        <option value={AUTO} title="Slows down where the run was recorded more finely">Auto</option>
        {SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
      </select>
      <span className="clock" data-testid="time">{t.toFixed(2)} s</span>
      <div className="track" ref={track} onPointerDown={scrub} onPointerMove={scrub} role="slider" tabIndex={0} aria-label="Time" aria-valuemin={0} aria-valuemax={record.time[n - 1]} aria-valuenow={t} aria-valuetext={`${t.toFixed(2)} seconds, row ${k + 1} of ${n}`}>
        <i />
        <i className="done" style={{ width: x(t) }} />
        <b style={{ left: x(t) }} />
        {width > 0 && <Events record={record} x={x} right={width} />}
      </div>
    </footer>
  )
}

/** Most important first: a label that would cover an earlier one is left to its tooltip. */
function Events({ record, x, right }: { record: RunRecord; x: (t: number) => number; right: number }) {
  const all = useMemo(() => events(record), [record])
  const taken: [number, number][] = []
  return all.map((e) => {
    const at = x(e.time)
    const wide = e.label.length * 6.8 + 12
    const before = at + wide > right
    const span: [number, number] = before ? [at - wide, at] : [at, at + wide]
    const fits = taken.every(([a, b]) => span[1] <= a || span[0] >= b)
    if (fits) taken.push(span)
    const about = `${e.label}, ${e.time.toFixed(2)} s. ${e.detail}`
    const props = { className: `event ${before ? 'before' : ''}`, style: { left: at }, title: about, 'data-event': e.label }
    const inside = <><i />{fits && <span>{e.label}</span>}</>
    return e.row === undefined ? <span key={`${e.label} ${e.time}`} {...props}>{inside}</span>
      : <button type="button" key={`${e.label} ${e.time}`} aria-label={`Go to ${about}`} onPointerDown={(p) => p.stopPropagation()} onClick={() => seek(e.row!)} {...props}>{inside}</button>
  })
}
