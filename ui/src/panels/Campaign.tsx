import { useEffect, useMemo, useRef, useState, type PointerEvent, type ReactNode } from 'react'
import { bins, why, type Campaign as Record, type Member } from '../campaign'
import { Button, Readout, Select } from '../design/components'
import { precise, reading, ticks } from '../format'
import { openMember, useStore } from '../store'
import { FlightPaths } from './FlightPaths'

const percent = (v: number) => `${precise(v * 100)}%`
const PAD = { left: 48, right: 16, top: 12, bottom: 34 }

/** A plot as wide as its card, with its axes in real pixels so that type never scales. */
function Plot({ label, height, children }: { label: string; height: number | 'square'; children: (w: number, h: number) => ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setWidth(Math.floor(e!.contentRect.width)))
    ro.observe(box.current!)
    return () => ro.disconnect()
  }, [])
  const tall = height === 'square' ? width - PAD.left - PAD.right + PAD.top + PAD.bottom : height
  return <div className="chart" ref={box}>{width > PAD.left + PAD.right && <svg width={width} height={tall} role="img" aria-label={label}>{children(width, tall)}</svg>}</div>
}

const scale = (lo: number, hi: number, a: number, b: number) => (v: number) => a + ((v - lo) / (hi - lo || 1)) * (b - a)
/** Round values that lie between two ends, wherever those are. */
const marks = (lo: number, hi: number, count: number) => {
  const step = ticks(hi - lo || 1, count)[1] ?? (hi - lo || 1)
  const from = Math.ceil(lo / step - 1e-9)
  return Array.from({ length: Math.max(0, Math.floor(hi / step + 1e-9) - from + 1) }, (_, i) => Number(((from + i) * step).toPrecision(12)))
}

function Axes({ x, y, xs, ys, w, h, across, up }: { x: (v: number) => number; y?: (v: number) => number; xs: number[]; ys?: number[]; w: number; h: number; across: string; up?: string }) {
  return <g className="axes">
    {ys?.map((v) => <g key={v}><line x1={PAD.left} x2={w - PAD.right} y1={y!(v)} y2={y!(v)} /><text x={PAD.left - 6} y={y!(v)} dy="0.32em" textAnchor="end">{precise(v)}</text></g>)}
    {xs.map((v) => <g key={v}>{ys && <line x1={x(v)} x2={x(v)} y1={PAD.top} y2={h - PAD.bottom} />}<text x={x(v)} y={h - PAD.bottom + 14} textAnchor="middle">{precise(v)}</text></g>)}
    <text x={(PAD.left + w - PAD.right) / 2} y={h - 4} textAnchor="middle">{across}</text>
    {up && <text transform={`translate(11 ${(PAD.top + h - PAD.bottom) / 2}) rotate(-90)`} textAnchor="middle">{up}</text>}
  </g>
}

/** Where each run came down, and ellipses the next should fall in. */
function Landings({ campaign: c, busy }: { campaign: Record; busy: boolean }) {
  const [over, setOver] = useState<{ run: Member; x: number; y: number }>()
  // Failures last, so that no pass is drawn over one.
  const landed = c.runs.filter((r) => r.landing).sort((a, b) => Number(b.passed) - Number(a.passed))
  const zone = c.zone
  const reach = useMemo(() => {
    const far = zone?.ellipses.at(-1)?.semi_axes_m[0] ?? 0
    return 1.08 * Math.max(1e-6, ...landed.flatMap((r) => r.landing!.map(Math.abs)), ...(zone?.centre_m ?? []).map((v) => Math.abs(v) + far))
  }, [c])
  return (
    <section className="tall">
      <h3>Landing Zone</h3>
      <div className="over">
        <Plot label="Landing Zone" height="square">{(w, h) => {
          const side = Math.min(w - PAD.left - PAD.right, h - PAD.top - PAD.bottom)
          const x = scale(-reach, reach, PAD.left, PAD.left + side)
          const y = scale(-reach, reach, PAD.top + side, PAD.top)
          const k = side / (2 * reach)
          const nearest = (e: PointerEvent<SVGRectElement>) => {
            const b = e.currentTarget.ownerSVGElement!.getBoundingClientRect()
            const [px, py] = [e.clientX - b.left, e.clientY - b.top]
            let best: [number, Member | undefined] = [14, undefined]
            for (const r of landed) { const d = Math.hypot(x(r.landing![0]) - px, y(r.landing![1]) - py); if (d < best[0]) best = [d, r] }
            setOver(best[1] && { run: best[1], x: x(best[1].landing![0]), y: y(best[1].landing![1]) })
          }
          const at = marks(-reach, reach, 6)
          return <>
            <Axes x={x} y={y} xs={at} ys={at} w={PAD.left + side + PAD.right} h={PAD.top + side + PAD.bottom} across="East of target, m" up="North of target, m" />
            {zone?.ellipses.map((e) => {
              const [a, b] = e.semi_axes_m
              return <ellipse key={e.chance} className="zone" rx={a * k} ry={b * k} transform={`translate(${x(zone.centre_m[0])} ${y(zone.centre_m[1])}) rotate(${-e.angle_deg})`} />
            })}
            {landed.map((r) => { const [px, py] = [x(r.landing![0]), y(r.landing![1])]; return r.passed ? <circle key={r.index} className="landed" cx={px} cy={py} r="3" /> : <path key={r.index} className="missed" d={`M${px - 4} ${py - 4}l8 8m0 -8l-8 8`} /> })}
            {zone && <path className="centre" d={`M${x(zone.centre_m[0] - zone.centre_error_m[0])} ${y(zone.centre_m[1])}H${x(zone.centre_m[0] + zone.centre_error_m[0])}M${x(zone.centre_m[0])} ${y(zone.centre_m[1] - zone.centre_error_m[1])}V${y(zone.centre_m[1] + zone.centre_error_m[1])}`} />}
            {zone?.ellipses.map((e) => {
              const [a, b] = e.semi_axes_m
              const turn = (e.angle_deg * Math.PI) / 180
              const top = Math.hypot(a * Math.sin(turn), b * Math.cos(turn))
              return <text key={e.chance} className="zone" x={x(zone.centre_m[0])} y={y(zone.centre_m[1] + top) - 4} textAnchor="middle">{percent(e.chance)}</text>
            })}
            {over && <circle className="ring" cx={over.x} cy={over.y} r="7" />}
            <rect x={PAD.left} y={PAD.top} width={side} height={side} fill="transparent" onPointerMove={nearest} onPointerLeave={() => setOver(undefined)} onClick={() => over && !busy && void openMember(over.run.index)} />
          </>
        }}</Plot>
        {over && <div className="note" style={{ left: over.x + 12, top: over.y + 12 }}><strong>Run {over.run.index}</strong><Readout rows={[{ name: 'East', value: `${reading(over.run.landing![0])} m` }, { name: 'North', value: `${reading(over.run.landing![1])} m` }]} /></div>}
      </div>
      <ul className="keys">
        <li><svg width="12" height="12" aria-hidden><circle className="landed" cx="6" cy="6" r="3" /></svg>Passed</li>
        {landed.some((r) => !r.passed) && <li><svg width="12" height="12" aria-hidden><path className="missed" d="M2 2l8 8m0 -8l-8 8" /></svg>Failed</li>}
        {zone && <>
          <li title="Where the next landing should fall with each chance, if misses are normally distributed. They allow for the spread being estimated from these runs"><svg width="16" height="12" aria-hidden><ellipse className="outline" cx="8" cy="6" rx="7" ry="4.5" /></svg>Where The Next Should Land</li>
          <li title="The mean landing, with its 95% interval east and north"><svg width="14" height="12" aria-hidden><path className="centre" d="M1 6h12M7 0v12" /></svg>Mean</li>
        </>}
      </ul>
      {zone && <table className="data"><tbody>{zone.ellipses.map((e) => <tr key={e.chance}><td>{percent(e.chance)} Zone</td><td className="num">{reading(2 * e.semi_axes_m[0])} by {reading(2 * e.semi_axes_m[1])} m</td><td className="num">Holds {percent(e.inside)}</td></tr>)}</tbody></table>}
    </section>
  )
}

/** A mark with its interval. An end that too few runs can bound is left open. */
function Whisker({ of, x, y, ends }: { of: { value: number; low: number | null; high: number | null }; x: (v: number) => number; y: number; ends: [number, number] }) {
  const [a, b] = [of.low === null ? ends[0] : x(of.low), of.high === null ? ends[1] : x(of.high)]
  return <g className="whisker">
    <path d={`M${a} ${y}H${b}${of.low === null ? '' : `M${a} ${y - 4}v8`}${of.high === null ? '' : `M${b} ${y - 4}v8`}`} />
    <rect x={x(of.value) - 3.5} y={y - 3.5} width="7" height="7" />
  </g>
}

function PassRate({ campaign: c }: { campaign: Record }) {
  const { rate } = c
  const from = Math.min(0.9, Math.floor((Math.min(rate.low!, c.required ?? 1) - 0.02) * 10) / 10)
  return (
    <section>
      <h3>Pass Rate</h3>
      <Plot label="Pass Rate" height={70}>{(w, h) => {
        const x = scale(Math.max(0, from), 1, PAD.left, w - PAD.right - 12)
        return <>
          <Axes x={(v) => x(v / 100)} xs={marks(Math.max(0, from) * 100, 100, 5)} w={w} h={h} across="Runs that pass, %" />
          {c.required !== undefined && <line className="required" x1={x(c.required)} x2={x(c.required)} y1={4} y2={h - PAD.bottom} />}
          <Whisker of={rate} x={x} y={20} ends={[0, w]} />
        </>
      }}</Plot>
      <table className="data"><tbody>
        <tr><td>Passed</td><td className="num">{c.passed} of {c.runs.length}, {percent(rate.value)}</td></tr>
        <tr title="Wilson's interval: the true rate lies in it 19 times in 20"><td>95% Interval</td><td className="num">{percent(rate.low!)} to {percent(rate.high!)}</td></tr>
        {c.required !== undefined && <tr><td>Required</td><td className="num">at least {percent(c.required)}</td></tr>}
      </tbody></table>
    </section>
  )
}

function Failures({ campaign: c, busy }: { campaign: Record; busy: boolean }) {
  return (
    <section>
      <h3>Failures</h3>
      {c.failures.length === 0 ? <p className="dim">None in {c.runs.length} runs.</p> : (
        <table className="data" aria-label="Failures"><tbody>
          {c.failures.map((f) => (
            <tr key={f.outcome + f.reason}>
              <td className="num">{f.runs}</td>
              <td>{why(f)}<div className="members">{f.examples.map((i) => <Button key={i} disabled={busy} title="Fly this run again and open it" onClick={() => void openMember(i)}>Run {i}</Button>)}</div></td>
            </tr>
          ))}
        </tbody></table>
      )}
    </section>
  )
}

function Results({ campaign: c }: { campaign: Record }) {
  return c.results.map((r) => {
    const { low, width, counts } = bins(r.values)
    const most = Math.max(...counts)
    const high = low + width * counts.length
    return (
      <section key={r.key}>
        <h3>{r.label}</h3>
        <Plot label={r.label} height={180}>{(w, h) => {
          const x = scale(low, high, PAD.left, w - PAD.right)
          const y = scale(0, most, h - PAD.bottom, 58)
          return <>
            <Axes x={x} y={y} xs={marks(low, high, 5)} ys={marks(0, most, 3)} w={w} h={h} across={r.unit} up="Runs" />
            {counts.map((n, i) => n > 0 && <rect key={i} className="bar" x={x(low + i * width) + 1} width={Math.max(1, x(low + width) - x(low) - 2)} y={y(n)} height={y(0) - y(n)}><title>{`${precise(low + i * width)} to ${precise(low + (i + 1) * width)} ${r.unit}: ${n} runs`}</title></rect>)}
            {r.quantiles.map((q, i) => <g key={q.q}>
              <title>{`${percent(q.q)} of runs are below ${precise(q.value)} ${r.unit}. 95% interval ${q.low === null ? 'open' : precise(q.low)} to ${q.high === null ? 'open' : precise(q.high)}`}</title>
              <Whisker of={q} x={x} y={12 + i * 15} ends={[PAD.left, w - PAD.right]} />
              <text className="named" x={PAD.left - 6} y={12 + i * 15} dy="0.32em" textAnchor="end">{q.q === 0.5 ? 'Median' : percent(q.q)}</text>
            </g>)}
          </>
        }}</Plot>
      </section>
    )
  })
}

/** Where nearly all the runs were at each moment. */
function Bands({ campaign: c }: { campaign: Record }) {
  const usual = c.bands.find((b) => b.key === 'position_m.2') ?? c.bands[0]!
  const [key, choose] = useState(usual.key)
  const [row, setRow] = useState<number>()
  const band = c.bands.find((b) => b.key === key) ?? usual
  const [lo, hi] = [Math.min(...band.lines[0]!), Math.max(...band.lines.at(-1)!)]
  const end = c.times.at(-1)!
  return (
    <section className="wide">
      <h3>Spread Over Time</h3>
      <Select label="Signal" value={band.key} onChange={choose} options={c.bands.map((b) => ({ value: b.key, label: b.label }))} />
      <div className="over">
        <Plot label={`${band.label} Over Time`} height={260}>{(w, h) => {
          const x = scale(0, end, PAD.left, w - PAD.right)
          const y = scale(lo, hi, h - PAD.bottom, PAD.top)
          const line = (v: number[]) => v.map((p, i) => `${x(c.times[i]!).toFixed(1)} ${y(p).toFixed(1)}`)
          const area = (a: number[], b: number[]) => `M${line(a).join('L')}L${line(b).reverse().join('L')}Z`
          const [least, lower, middle, upper, most] = band.lines as [number[], number[], number[], number[], number[]]
          return <>
            <Axes x={x} y={y} xs={marks(0, end, 8)} ys={marks(lo, hi, 5)} w={w} h={h} across="Time, s" up={band.unit} />
            <path className="outer" d={area(least, most)} /><path className="inner" d={area(lower, upper)} />
            <path className="median" d={`M${line(middle).join('L')}`} />
            {row !== undefined && <line className="cursor" x1={x(c.times[row]!)} x2={x(c.times[row]!)} y1={PAD.top} y2={h - PAD.bottom} />}
            <rect x={PAD.left} y={PAD.top} width={w - PAD.left - PAD.right} height={h - PAD.top - PAD.bottom} fill="transparent" onPointerLeave={() => setRow(undefined)}
              onPointerMove={(e) => { const b = e.currentTarget.getBoundingClientRect(); setRow(Math.max(0, Math.min(c.times.length - 1, Math.round(((e.clientX - b.left) / b.width) * (c.times.length - 1))))) }} />
          </>
        }}</Plot>
        {row !== undefined && <div className="note corner"><strong>{reading(c.times[row]!)} s</strong><Readout rows={['95%', '75%', 'Median', '25%', '5%'].map((name, i) => ({ name, value: `${reading(band.lines[4 - i]![row]!)} ${band.unit}` }))} /></div>}
      </div>
      <ul className="keys">
        <li><i className="swatch outer" />5% to 95% of Runs</li><li><i className="swatch inner" />25% to 75%</li><li><i className="key" />Median</li>
      </ul>
    </section>
  )
}

export function Campaign({ campaign: c }: { campaign: Record }) {
  const busy = useStore((s) => s.job.state === 'running')
  const problem = useStore((s) => s.memberError)
  return (
    <div className={`campaign ${c.corridor ? 'split' : ''}`} role="region" aria-label="Campaign">
      {c.corridor && <FlightPaths campaign={c} corridor={c.corridor} />}
      <div className="told">
      {c.description && <p>{c.description}</p>}
      {busy && <p role="status">Flying that run again.</p>}
      {problem && <pre className="log" role="alert">{problem}</pre>}
      <div className="cards">
        {c.runs.some((r) => r.landing) && <Landings campaign={c} busy={busy} />}
        <div className="stack"><PassRate campaign={c} /><Failures campaign={c} busy={busy} /></div>
        <section>
          <h3>What Varies</h3>
          <table className="data"><tbody>{c.vary.map((v) => <tr key={v.path} title={v.path}><td>{v.label}</td><td className="num">± {precise(v.by)} {v.unit}</td><td className="dim">{v.kind === 'normal' ? 'Standard Deviation' : 'Evenly Spread'}</td></tr>)}</tbody></table>
        </section>
        <Results campaign={c} />
        {c.bands.length > 0 && c.times.length > 1 && <Bands campaign={c} />}
      </div>
      </div>
    </div>
  )
}
