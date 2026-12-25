import { Line, OrbitControls } from '@react-three/drei'
import { Canvas, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef, useState } from 'react'
import { DoubleSide, Vector3 } from 'three'
import { drawn, type Hand, type Marks, marks, moved, type Part, partsOf, rootOf, type Slider, sliders } from '../craft'
import { Button, Empty } from '../design/components'
import { token, useTheme } from '../design/theme'
import { useDescription } from '../describe'
import { precise, quantity, titled } from '../format'
import type { RunRecord } from '../record'
import { type Craft as Body, type P, sceneOf } from '../scene'
import { useStore } from '../store'
import { Look } from './Craft'
import { Arrow, Parts } from './Lander'
import { Dots, Label, NoWebGL, Place } from './Trajectory'

const SHOWS = { thrust: 'Thrust', centre: 'Centre Of Mass', contact: 'Contact', sizes: 'Dimensions', axes: 'Axes' }
type Show = keyof typeof SHOWS
const has = (m: Marks, what: Show) => what === 'axes' || (what === 'centre' ? !!m.centre : m[what].length > 0)

/** Drawn over the craft, so that what is inside it can be seen. */
function Overlay({ of: m, shown, long }: { of: Marks; shown: Set<Show>; long: number }) {
  const origin = m.centre ?? [0, 0, 0]
  const over = { depthTest: false, transparent: true, renderOrder: 20 }
  return <>
    {shown.has('thrust') && <>
      {m.thrust.length > 0 && <Dots at={m.thrust.map((t) => t.at)} color="force" size={9} over />}
      {m.thrust.map((t) => <Line key={t.part} points={[t.at, t.at.map((v, i) => v + (t.out ?? [0, 0, -1])[i]! * long * 0.16) as P]} color={token('force')} lineWidth={2} {...over} />)}
      {m.swivel && <mesh position={[m.swivel.at[0], m.swivel.at[1], m.swivel.at[2] - long * 0.35]} rotation={[Math.PI / 2, 0, 0]} renderOrder={15}>
        <coneGeometry args={[long * 0.7 * Math.tan((m.swivel.angle * Math.PI) / 180), long * 0.7, 40, 1, true]} /><meshBasicMaterial color={token('limit')} transparent opacity={0.28} side={DoubleSide} depthWrite={false} />
      </mesh>}
    </>}
    {shown.has('contact') && m.contact.map((c, i) => <Line key={i} points={Array.from({ length: 49 }, (_, j): P => { const [a, b] = [c.radius * Math.cos((j * Math.PI) / 24), c.radius * Math.sin((j * Math.PI) / 24)]; return c.facing === 'z' ? [c.at[0] + a, c.at[1] + b, c.at[2]] : [c.at[0], c.at[1] + a, c.at[2] + b] })} color={token('limit')} lineWidth={3} {...over} />)}
    {shown.has('sizes') && m.sizes.map((s) => <Line key={s.name} points={[s.from, s.to]} color={token('text')} lineWidth={1.4} />)}
    {shown.has('sizes') && <Dots at={m.sizes.flatMap((s) => [s.from, s.to])} color="text" size={5} />}
    {shown.has('axes') && [0, 1, 2].map((i) => <Arrow key={i} over from={origin} push={{ dir: [0, 1, 2].map((j) => (i === j ? 1 : 0)) as P, share: 1 }} long={long * 0.55} thick={long * 0.008} color={`axis-${i + 1}`} />)}
    {shown.has('centre') && m.centre && <Dots at={[m.centre]} color="text" size={13} over />}
  </>
}

/** Draws again when something changes, and starts far enough back to see the whole craft. */
function View({ of: c, sizes, on }: { of: Body; sizes: Marks['sizes']; on: unknown }) {
  const { camera, size: box, invalidate } = useThree()
  const controls = useRef<{ target: Vector3; update: () => void }>(null)
  const { middle, reach } = useMemo(() => {
    const ends = [...c.spine, ...sizes.flatMap((s) => [s.from, s.to])]
    const middle = new Vector3(...c.spine[0]).add(new Vector3(...c.spine[1])).multiplyScalar(0.5)
    return { middle, reach: Math.max(c.tall / 2, ...ends.map((p) => middle.distanceTo(new Vector3(...p)))) * Math.max(1, (c.away ?? 0) / 2.3) } // Panels and arms reach past the body.
  }, [c, sizes])
  useEffect(() => {
    const narrow = Math.max(1, (1.2 * box.height) / box.width)
    controls.current!.target.copy(middle)
    camera.position.copy(middle).add(new Vector3(2, -3, 1.4).setLength((reach / Math.sin((15 * Math.PI) / 180)) * narrow))
    controls.current!.update()
  }, [middle, reach, camera, box.width, box.height])
  useEffect(() => invalidate(), [on, middle, box.width, box.height, invalidate])
  return <OrbitControls ref={controls as never} enableDamping={false} enablePan={false} minDistance={reach * 1.2} maxDistance={reach * 15} />
}

/** One craft up close, in its own axes, with its moving parts as they were at the time on show or as put by hand. */
function Model({ record: r, craft: c, hand, shown, lit, pick }: { record: RunRecord; craft: Body; hand?: Hand; shown: Set<Show>; lit?: string; pick: (id?: string) => void }) {
  const k = useStore((s) => s.k)
  const theme = useTheme()
  const layer = useRef<HTMLDivElement>(null)
  const m = useMemo(() => marks(r, c), [r, c])
  const by = hand && moved(r, c, hand)
  const [a, b] = c.spine
  const long = Math.max(c.tall, 1)
  const floor = c.shape.kind === 'port' ? -c.shape.radius : Math.min(a[2], b[2]) - (a[2] === b[2] ? (c.girth ?? 0) * Math.hypot(...b.map((v, i) => v - a[i]!)) : 0)
  const squares = Math.ceil(long * 1.5) * 2
  const origin = m.centre ?? [0, 0, 0]
  return (
    <NoWebGL>
      <div className="labels" ref={layer}>
        {shown.has('sizes') && m.sizes.map((s) => {
          const at = s.from.map((v, i) => (v + s.to[i]!) / 2) as P
          const text = `${s.name} ${precise(s.metres)} m`
          return <Label key={s.name} at={at} kind="size">{at[0] > 0 ? text : <b>{text}</b>}</Label> // Away from the craft, on either side.
        })}
        {shown.has('axes') && ['x', 'y', 'z'].map((name, i) => <Label key={name} at={origin.map((v, j) => v + (i === j ? long * 0.66 : 0)) as P} kind="size">{name}</Label>)}
        {shown.has('centre') && m.centre && <Label at={m.centre} kind="size mass">Centre Of Mass</Label>}
      </div>
      <Canvas key={theme + c.label} flat frameloop="demand" dpr={[1, 2]} onPointerMissed={() => pick()} camera={{ fov: 30, up: [0, 0, 1], near: long / 100, far: long * 60 }}>
        <ambientLight intensity={1.3} /><directionalLight position={[-1, -2, 3]} intensity={2.4} />
        <gridHelper args={[squares, squares, token('line'), token('grid')]} rotation={[Math.PI / 2, 0, 0]} position={[0, 0, floor]} />
        <Parts.Provider value={{ lit, pick }}><Look shape={by?.shape ?? c.shape} k={by ? 0 : k} push={by ? by.push : c.push?.(k)} /></Parts.Provider>
        <Overlay of={m} shown={shown} long={long} />
        <Place layer={layer} />
        <View of={c} sizes={m.sizes} on={[lit, hand, shown]} />
      </Canvas>
    </NoWebGL>
  )
}

/** One part and the parts of it. Choosing it marks it on the model, and the other way round. */
function Branch({ part: p, depth, open, toggle, chosen, choose, over }: { part: Part; depth: number; open: Set<string>; toggle: (id: string) => void; chosen?: string; choose: (id: string) => void; over: (id?: string) => void }) {
  const shown = open.has(p.id)
  const root = useRef<HTMLLIElement>(null)
  useEffect(() => { if (chosen === p.id) root.current!.scrollIntoView({ block: 'nearest' }) }, [chosen, p.id])
  return (
    <li ref={root} style={{ '--depth': depth } as React.CSSProperties}>
      <div className="node" onPointerEnter={() => over(p.id)} onPointerLeave={() => over()}>
        <button type="button" className="fold" aria-label={`${shown ? 'Close' : 'Open'} ${p.label}`} aria-expanded={shown} onClick={() => toggle(p.id)}><svg viewBox="0 0 10 10" aria-hidden><path d="M3 1.5 7 5 3 8.5" fill="none" stroke="currentColor" strokeWidth="1.5" /></svg></button>
        <button type="button" className="part" aria-pressed={chosen === p.id} onClick={() => choose(p.id)}>{p.label}</button>
      </div>
      {shown && <>
        {p.rows.length > 0 && <table className="data" aria-label={p.label}><tbody>
          {p.rows.map((v) => <tr key={v.path + v.label} title={[v.path, v.source && titled(v.source)].filter(Boolean).join('\n')}><td>{v.label}</td><td className="num">{typeof v.value === 'number' && v.path === v.key ? `${precise(v.value)} ${v.unit}` : quantity(v.value, v.unit)}</td></tr>)}
        </tbody></table>}
        {p.parts.length > 0 && <ul>{p.parts.map((q) => <Branch key={q.id} part={q} depth={depth + 1} {...{ open, toggle, chosen, choose, over }} />)}</ul>}
      </>}
    </li>
  )
}

/** Moves the parts by hand, only as far as the scenario lets them go. */
function ByHand({ all, hand, set }: { all: Slider[]; hand?: Hand; set: (h?: Hand) => void }) {
  return (
    <div className="hand">
      <div className="switch" role="group" aria-label="Moving Parts">
        <Button aria-pressed={!hand} onClick={() => set(undefined)}>Follow Flight</Button><Button aria-pressed={!!hand} onClick={() => set(hand ?? {})}>By Hand</Button>
      </div>
      {hand && all.map((s) => {
        const value = hand[s.id] ?? s.min
        return <label key={s.id}><span>{s.label}</span><input type="range" min={s.min} max={s.max} step={s.step} value={value} onChange={(e) => set({ ...hand, [s.id]: Number(e.target.value) })} /><span className="num">{quantity(Number(value.toPrecision(3)), s.unit)}</span></label>
      })}
    </div>
  )
}

export function CraftView({ record: r }: { record: RunRecord }) {
  const { is, error } = useDescription(r)
  const scene = useMemo(() => sceneOf(r), [r])
  const tree = useMemo(() => (is ? partsOf(is) : []), [is])
  const [seen, see] = useState(0)
  const [chosen, setChosen] = useState<string>()
  const [over, setOver] = useState<string>()
  const [open, setOpen] = useState<Set<string>>(new Set())
  const [shown, setShown] = useState<Set<Show>>(new Set(['thrust', 'centre']))
  const [hand, setHand] = useState<Hand>()
  // Another run may have other parts.
  useEffect(() => { see(0); setChosen(undefined); setOver(undefined); setHand(undefined) }, [r])
  useEffect(() => setOpen(new Set(tree.flatMap((p) => [p.id, ...p.parts.map((q) => q.id)]))), [tree])
  const craft = scene?.craft[seen] ?? scene?.craft[0]
  const can = useMemo(() => (craft ? sliders(r, craft) : []), [r, craft])
  const m = useMemo(() => craft && marks(r, craft), [r, craft])
  const sizeless = !craft || craft.shape.kind === 'point'
  const unsized = <Empty title="No Shape Recorded">The run does not say how big the craft is, so it is not drawn.</Empty>
  if (sizeless && is && !tree.length) return unsized
  if (!craft && error) return <Empty title="Could Not Describe This Run">{error}</Empty>

  /** The tree and the scene list the same craft in the same order. */
  // Two alike are described once.
  const own = tree[seen] ?? tree[0]
  const root = own?.id ?? ''
  const toggle = <T,>(set: Set<T>, one: T) => { const next = new Set(set); if (!next.delete(one)) next.add(one); return next }
  const swap = (i: number) => { see(i); setHand(undefined) }
  const choose = (id: string) => {
    setChosen(chosen === id ? undefined : id)
    const i = tree.findIndex((p) => p.id === rootOf(id))
    if (tree[seen] && i !== seen && scene?.craft[i]) swap(i)
  }
  /** What was pressed on the model may have no numbers of its own, so the nearest part that has is chosen. */
  const pick = (part?: string) => {
    if (part === undefined) return setChosen(undefined)
    const path = [root]
    let at = own
    for (const name of part.split('/')) { at = at?.parts.find((p) => p.id === `${path.join('/')}/${name}`); if (!at) break; path.push(name) }
    const id = path.join('/')
    setChosen(id)
    setOpen(new Set([...open, ...path.map((_, i) => path.slice(0, i + 1).join('/'))]))
  }
  const marked = over ?? chosen
  const lit = marked !== undefined && rootOf(marked) === root ? drawn(marked) : undefined
  return (
    <div className="page">
      <div className="craft-view">
        <div className="model">
          {sizeless ? unsized : <Model record={r} craft={craft} hand={hand} shown={shown} lit={lit} pick={pick} />}
          {!sizeless && <ul className="legend"><li>Squares of 1 m</li></ul>}
          <div className="views">
            {scene!.craft.length > 1 && <div role="group" aria-label="Craft">{scene!.craft.map((c, i) => <Button key={c.label} aria-pressed={c === craft} onClick={() => { swap(i); setChosen(undefined) }}>{c.label}</Button>)}</div>}
            {!sizeless && <div role="group" aria-label="Marks">{(Object.keys(SHOWS) as Show[]).filter((s) => has(m!, s)).map((s) => <Button key={s} aria-pressed={shown.has(s)} onClick={() => setShown(toggle(shown, s))}>{SHOWS[s]}</Button>)}</div>}
          </div>
        </div>
        <div className="scroll">
          {!sizeless && can.length > 0 && <ByHand all={can} hand={hand} set={setHand} />}
          <ul className="tree" aria-label="Parts">{tree.map((p) => <Branch key={p.id} part={p} depth={0} open={open} toggle={(id) => setOpen(toggle(open, id))} chosen={chosen} choose={choose} over={setOver} />)}</ul>
          {error && <Empty title="Could Not Describe This Run">{error}</Empty>}
        </div>
      </div>
    </div>
  )
}
