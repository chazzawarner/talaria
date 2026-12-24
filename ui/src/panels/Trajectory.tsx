import { Line, OrbitControls } from '@react-three/drei'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Component, useEffect, useImperativeHandle, useMemo, useRef, useState, type MouseEvent, type PointerEvent, type ReactNode, type RefObject } from 'react'
import type { Line2, LineGeometry } from 'three-stdlib'
import { Vector3 } from 'three'
import { Button, Empty, Tag } from '../design/components'
import { Icon } from '../design/Icon'
import { token, useTheme } from '../design/theme'
import { precise, titled } from '../format'
import type { RunRecord } from '../record'
import { pointing, signals } from '../signals'
import { hover, seek, useStore } from '../store'
import { Lander } from './Lander'
import { State, useTip } from './State'

type P = [number, number, number]
const ANGLE: P = [0.75, -1, 0.42]
/** What the buttons outside the canvas can ask of the camera inside it. */
type Rig = { reset: () => void; zoom: (by: number) => void; from: (d: P) => void }

/** Positions are drawn relative to the target in the recorded frame, in metres, third axis up. */
export function Trajectory({ record: r, panel }: { record: RunRecord; panel: string }) {
  const theme = useTheme()
  const [follow, setFollow] = useState(false)
  const rig = useRef<Rig>(null)
  const gizmo = useRef<HTMLDivElement>(null)
  const listsFailures = useStore((s) => s.failuresIn === panel)
  const root = useRef<HTMLDivElement>(null)
  const layer = useRef<HTMLDivElement>(null)
  const scene = useMemo(() => {
    const raw = r.telemetry.position_m as number[][] | undefined
    if (!r.start || !r.target || (raw?.[0] && raw[0].length !== 3)) return
    const local = (p: number[]): P => [p[0]! - r.target![0]!, p[1]! - r.target![1]!, p[2]! - r.target![2]!]
    const flown = (raw ?? []).map(local)
    const all = [...flown, local(r.start), [0, 0, 0] as P]
    const lo = [0, 1, 2].map((i) => Math.min(...all.map((p) => p[i]!)))
    const hi = [0, 1, 2].map((i) => Math.max(...all.map((p) => p[i]!)))
    return {
      flown, plan: ((r.telemetry.reference_position_m as number[][]) ?? []).map(local), start: local(r.start),
      centre: lo.map((v, i) => (v + hi[i]!) / 2) as P, size: Math.max(1, ...hi.map((v, i) => v - lo[i]!)), top: hi[2]!,
      up: pointing(r), body: r.body ?? { radius: 1.5, height: 2 },
    }
  }, [r])
  const all = useMemo(() => signals(r), [r])
  const pick = useRef<Pick>(null)
  const pressed = useRef<[number, number]>([0, 0])
  const [tip, setTip] = useTip<Hit & { x: number; y: number }>(r, root)
  const leave = () => { hover(undefined); setTip(undefined) }
  const move = (e: PointerEvent<HTMLElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const [x, y] = [e.clientX - box.left, e.clientY - box.top]
    const hit = e.buttons === 0 && (e.target as HTMLElement).tagName === 'CANVAS' ? pick.current?.(x, y) : undefined
    if (!hit) return leave()
    hover(hit.k)
    setTip({ ...hit, x, y })
  }
  /** A press that turned the camera is not a click on the path. */
  const click = (e: MouseEvent) => {
    if (tip && Math.hypot(e.clientX - pressed.current[0], e.clientY - pressed.current[1]) < 4) seek(tip.k)
  }
  if (!scene) return <Empty title="No Path To Draw">This record has no three-part position with a start and target.</Empty>
  const failed = listsFailures ? r.checks.filter((c) => !c.passed) : []
  const row = (color: string, text: string, height: number) => <li><i className="key" style={{ background: `var(--${color})`, height }} />{text}</li>
  return (
    <div ref={root} className={`trajectory ${tip ? 'aiming' : ''}`} onPointerMove={move} onPointerLeave={leave} onPointerDownCapture={(e) => { pressed.current = [e.clientX, e.clientY] }} onClick={click}>
      <NoWebGL>
        <Labels record={r} scene={scene} layer={layer} />
        <Canvas key={theme} flat frameloop="demand" dpr={[1, 2]} camera={{ fov: 35, up: [0, 0, 1], near: scene.size / 20000, far: scene.size * 40 }}>
          <Camera rig={rig} follow={follow} scene={scene} />
          <Ground size={scene.size} />
          <NearGround />
          {r.glideHalfAngleDeg !== undefined && <GlideSlope angle={r.glideHalfAngleDeg} size={scene.size} top={scene.top} />}
          {scene.flown.length > 1 && <Flight record={r} scene={scene} />}
          <Place layer={layer} gizmo={gizmo} tall={scene.body.height} />
          <Picker pick={pick} scene={scene} />
        </Canvas>
      </NoWebGL>
      <ul className="legend">
        {scene.flown.length > 1 && <>{row('flown', 'Flown', 3)}{scene.plan.length > 0 && row('plan', 'Plan', 6)}<li title="Leaves the nozzle opposite to the applied force. Its length is the throttle"><i className="key" style={{ background: 'var(--force)', height: 3 }} />Exhaust</li><li title="The run records no attitude, so the lander is drawn pointing along its recorded thrust"><LanderIcon />Lander <Tag>Attitude Calculated</Tag></li></>}
        {r.glideHalfAngleDeg !== undefined && <li><MeshIcon />Glide Slope</li>}
      </ul>
      <div className="views" role="group" aria-label="Camera">
        <Button aria-pressed={follow} title="The camera moves along with the vehicle" onClick={() => setFollow(!follow)}>Follow</Button>
        <div><Button aria-label="Zoom Out" title="Zoom Out" onClick={() => rig.current?.zoom(1.35)}><Icon name="minus" /></Button><Button aria-label="Zoom In" title="Zoom In" onClick={() => rig.current?.zoom(1 / 1.35)}><Icon name="plus" /></Button></div>
        <Button onClick={() => { setFollow(false); rig.current?.reset() }}>Reset</Button>
      </div>
      <Gizmo box={gizmo} frame={r.frame} onPick={(d) => rig.current?.from(d)} />
      {failed.length > 0 && (
        <ul className="failures" aria-label="Failed Checks">
          {failed.map((c) => <li key={c.name}><Icon name="cross" /><span>{titled(c.name)}</span><span className="num">{precise(c.value)} {c.unit}</span><span className="num dim">limit {precise(c.limit)}</span></li>)}
        </ul>
      )}
      {tip && <State all={all} time={r.time} k={tip.k} x={tip.x} y={tip.y} />}
      {scene.flown.length === 0 && <div className="overlay"><Empty title="Nothing Was Flown">{r.guidance.message}</Empty></div>}
    </div>
  )
}
type Hit = { k: number }
type Pick = (x: number, y: number) => Hit | undefined

/** A surface is keyed by a patch of mesh, so it is not read as a line. */
const MeshIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M4 1h11l-3 10H1zM9.5 1l-3 10M2.5 6h11" fill="none" stroke="var(--limit)" strokeWidth="1.2" /></svg>
const LanderIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M5 2h6l1 5H4z" fill="var(--craft)" /><path d="M4.5 6 2 11M11.5 6 14 11" stroke="var(--craft)" strokeWidth="1.4" /></svg>

/** Finds what is under the pointer: the lander first, then the nearest recorded row on the path. */
function Picker({ pick, scene }: { pick: RefObject<Pick | null>; scene: Scene }) {
  const { camera, size } = useThree()
  useImperativeHandle(pick, () => (x, y) => {
    const screen = (p: Vector3) => { p.project(camera); return p.z > 1 ? undefined : [((p.x + 1) / 2) * size.width, ((1 - p.y) / 2) * size.height] as const }
    /** Distance to a segment, and how far along it. */
    const near = (a?: readonly [number, number], b?: readonly [number, number]): [number, number] => {
      if (!a || !b) return [Infinity, 0]
      const [dx, dy] = [b[0] - a[0], b[1] - a[1]]
      const f = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1)))
      return [Math.hypot(x - a[0] - f * dx, y - a[1] - f * dy), f]
    }
    const { k } = useStore.getState()
    const now = scene.flown[k]
    if (now) {
      const foot = new Vector3(...now)
      const tall = scene.body.height
      const [a, b] = [screen(foot.clone()), screen(foot.clone().addScaledVector(new Vector3(...scene.up[k]!), tall))]
      if (a && b && near(a, b)[0] < Math.max(16, Math.hypot(b[0] - a[0], b[1] - a[1]) * 0.6)) return { k }
    }
    let best: [number, number] = [12, -1]
    let a = scene.flown[0] && screen(new Vector3(...scene.flown[0]))
    for (let i = 1; i < scene.flown.length; i++) {
      const b = screen(new Vector3(...scene.flown[i]!))
      const [d, f] = near(a, b)
      if (d < best[0]) best = [d, f < 0.5 ? i - 1 : i]
      a = b
    }
    return best[1] < 0 ? undefined : { k: best[1] }
  }, [camera, size, scene])
  return null
}

type Scene = { flown: P[]; plan: P[]; start: P; centre: P; size: number; top: number; up: P[]; body: { radius: number; height: number } }

function Camera({ rig, follow, scene }: { rig: RefObject<Rig | null>; follow: boolean; scene: Scene }) {
  const { camera, invalidate, size } = useThree()
  const controls = useRef<{ target: Vector3; update: () => void }>(null)
  const k = useStore((s) => s.k)
  const now = scene.flown[k]
  const before = useRef(false)
  const closest = scene.body.height * 5
  const narrow = size.width < size.height
  /** Puts the camera at an offset from what it looks at. */
  const place = (target: Vector3, offset: Vector3) => {
    camera.position.copy(target).add(offset)
    controls.current!.target.copy(target)
    controls.current!.update()
    invalidate()
  }
  const offset = () => camera.position.clone().sub(controls.current!.target)
  const reset = () => place(new Vector3(...scene.centre), new Vector3(...ANGLE).setLength(scene.size * (narrow ? 3.4 : 2.9)))
  useImperativeHandle(rig, () => ({
    reset,
    zoom: (by) => place(controls.current!.target.clone(), offset().setLength(Math.min(scene.size * 12, Math.max(closest, offset().length() * by)))),
    from: (d) => place(controls.current!.target.clone(), new Vector3(...d).setLength(offset().length())),
  }))
  // A run of the same shape keeps the view, so two runs can be compared by switching between them.
  useEffect(reset, [scene.centre.join(), scene.size, camera])
  useEffect(() => {
    const entered = follow && !before.current
    before.current = follow
    if (follow && now) place(new Vector3(...now), entered ? offset().clampLength(0, scene.body.height * 11) : offset())
  }, [follow, now, scene])
  return <OrbitControls ref={controls as never} makeDefault enableDamping={false} enablePan={!follow} minDistance={closest} maxDistance={scene.size * 12} />
}

function Ground({ size }: { size: number }) {
  const step = 10 ** Math.floor(Math.log10(size)) / 2
  const half = Math.ceil(size / step) * step * 0.75
  const n = Math.round(half / step)
  const points = useMemo(() => {
    const out: P[] = []
    for (let i = -n; i <= n; i++) out.push([i * step, -n * step, 0], [i * step, n * step, 0], [-n * step, i * step, 0], [n * step, i * step, 0])
    return out
  }, [n, step])
  return <Line points={points} segments color={token('line')} lineWidth={1} />
}

/** Five-metre squares round the target, to judge the lander's size by. From far off they would only be a smudge. */
function NearGround() {
  const grid = useRef<Line2>(null)
  useFrame(({ camera }) => { grid.current!.visible = camera.position.length() < 400 })
  const points = useMemo(() => Array.from({ length: 21 }, (_, i) => (i - 10) * 5).flatMap((v): P[] => [[v, -50, 0], [v, 50, 0], [-50, v, 0], [50, v, 0]]), [])
  return <Line ref={grid as never} points={points} segments color={token('line')} lineWidth={1} />
}

/** The recorded limit as a shape: a cone with its point on the target. */
function GlideSlope({ angle, size, top }: { angle: number; size: number; top: number }) {
  const { rings, spokes } = useMemo(() => {
    const slope = Math.tan((angle * Math.PI) / 180)
    const height = Math.min(top, (size * 0.9) / slope) // A shallow limit would otherwise fill the view.
    const around = (z: number, i: number, n: number): P => [z * slope * Math.cos((2 * Math.PI * i) / n), z * slope * Math.sin((2 * Math.PI * i) / n), z]
    return {
      rings: [0.25, 0.5, 0.75, 1].map((f) => Array.from({ length: 97 }, (_, i) => around(height * f, i, 96))),
      spokes: Array.from({ length: 16 }, (_, i) => [[0, 0, 0] as P, around(height, i, 16)]).flat(),
    }
  }, [angle, size, top])
  const color = token('limit')
  return <>
    {rings.map((points, i) => <Line key={i} points={points} color={color} lineWidth={1.2} transparent opacity={0.6} />)}
    <Line points={spokes} segments color={color} lineWidth={1} transparent opacity={0.28} />
  </>
}

/** Labels are ordinary page elements above the canvas. Each carries its position in the scene. */
const Label = ({ at, kind, children }: { at: P; kind: string; children?: ReactNode }) => (
  <span className={`label-3d ${kind}`} data-at={at.join()}><i>{kind === 'end' && <Icon name="cross" />}</i>{children}</span>
)

function Labels({ record: r, scene, layer }: { record: RunRecord; scene: Scene; layer: RefObject<HTMLDivElement | null> }) {
  const k = useStore((s) => s.k)
  const now = scene.flown[k]
  const over = useStore((s) => s.hover)
  const ghost = over === undefined || over === k ? undefined : scene.flown[over]
  return (
    <div className="labels" ref={layer} data-testid="viewport-time" data-time={r.time[k]}>
      {(!now || k < r.time.length - 1) && <Label at={[0, 0, 0]} kind="target" />}
      {!scene.flown.length && <Label at={scene.start} kind="start">Start</Label>}
      {!r.verdict.passed && scene.flown.length > 0 && <Label at={scene.flown.at(-1)!} kind="end" />}
      {ghost && <Label at={ghost} kind="ghost" />}
      {now && <Label at={now} kind="now" />}
    </div>
  )
}

const AXES = [0, 1, 2].flatMap((i) => [1, -1].map((sign) => ({ i, sign, d: [0, 1, 2].map((j) => (i === j ? sign : 0)) as P })))
const ENU = [['East', 'West'], ['North', 'South'], ['Up', 'Down']]

/** Which way the axes point, and a way to look along each of them. */
function Gizmo({ box, frame, onPick }: { box: RefObject<HTMLDivElement | null>; frame: string; onPick: (d: P) => void }) {
  const name = (i: number, sign: number) => (frame.endsWith('_enu') ? ENU[i]![sign > 0 ? 0 : 1]! : `${sign > 0 ? '' : '−'}${'xyz'[i]}`)
  return (
    <div className="gizmo" ref={box} role="group" aria-label="View Direction">
      <svg viewBox="-46 -46 92 92" aria-hidden>{[0, 1, 2].map((i) => <line key={i} stroke={`var(--axis-${i + 1})`} strokeWidth="2" />)}</svg>
      {AXES.map(({ i, sign, d }) => (
        <button type="button" key={name(i, sign)} className={sign > 0 ? '' : 'back'} data-at={d.join()} style={{ background: `var(--axis-${i + 1})` }} aria-label={`View From ${name(i, sign)}`} title={`View From ${name(i, sign)}`}
          onClick={() => onPick(i === 2 ? [0, -0.001, sign] : d)}>{sign > 0 && name(i, 1)[0]}</button>
      ))}
    </div>
  )
}

/** Moves the labels to where the camera sees their positions, whenever the scene is drawn. */
function Place({ layer, gizmo, tall }: { tall: number; layer: RefObject<HTMLDivElement | null>; gizmo: RefObject<HTMLDivElement | null> }) {
  useFrame(({ camera, size }) => {
    camera.updateMatrixWorld()
    for (const el of layer.current?.children ?? []) {
      const p = new Vector3(...((el as HTMLElement).dataset.at!.split(',').map(Number) as P)).project(camera)
      ;(el as HTMLElement).style.transform = `translate(${((p.x + 1) / 2) * size.width}px, ${((1 - p.y) / 2) * size.height}px)`
      if (el.classList.contains('now')) {
        // Drawn to scale the lander is a speck from far off, so a dot marks it until it can be seen.
        const away = camera.position.distanceTo(new Vector3(...((el as HTMLElement).dataset.at!.split(',').map(Number) as P)))
        el.classList.toggle('far', (tall / away) * size.height < 16)
      }
    }
    const turn = camera.quaternion.clone().invert()
    const lines = gizmo.current?.querySelectorAll('line')
    gizmo.current?.querySelectorAll('button').forEach((el, n) => {
      const v = new Vector3(...(el.dataset.at!.split(',').map(Number) as P)).applyQuaternion(turn).multiplyScalar(34)
      el.style.transform = `translate(${v.x}px, ${-v.y}px)`
      el.style.zIndex = String(Math.round(v.z) + 40)
      if (n % 2 === 0) { lines![n / 2]!.setAttribute('x2', String(v.x)); lines![n / 2]!.setAttribute('y2', String(-v.y)) }
    })
  })
  return null
}

function Flight({ record: r, scene }: { record: RunRecord; scene: Scene }) {
  const k = useStore((s) => s.k)
  const over = useStore((s) => s.hover)
  const past = useRef<Line2>(null)
  const invalidate = useThree((s) => s.invalidate)
  useEffect(() => {
    if (past.current) (past.current.geometry as LineGeometry).instanceCount = k
    invalidate()
  }, [k, over, scene, invalidate])
  const now = scene.flown[k]
  if (!now) return null
  const force = (r.telemetry.applied_force_n as number[][] | undefined)?.[k]
  const most = r.thrustLimits?.[1]
  const last = scene.flown.length - 1
  return <>
    {scene.plan.length > 1 && <Line points={scene.plan} color={token('plan')} lineWidth={7} transparent opacity={0.45} depthWrite={false} renderOrder={1} />}
    <Line points={scene.flown} color={token('flown')} lineWidth={1.2} transparent depthWrite={false} opacity={0.7} renderOrder={2} />
    <Line ref={past as never} points={scene.flown} color={token('flown')} lineWidth={2.6} transparent depthTest={false} depthWrite={false} renderOrder={3} />
    <Line points={[now, [now[0], now[1], 0]]} color={token('text-faint')} lineWidth={1} />
    <ambientLight intensity={1.3} />
    <directionalLight position={[-1, -2, 3]} intensity={2.4} />
    {/* Ground contact ends a run, so only the last row can be touching. */}
    <Lander at={now} up={scene.up[k]!} throttle={force && most ? Math.hypot(...force) / most : 0} radius={scene.body.radius} height={scene.body.height} touching={k === last && now[2] < 0.05} />
  </>
}

class NoWebGL extends Component<{ children: ReactNode }, { error?: Error }> {
  state: { error?: Error } = {}
  static getDerivedStateFromError = (error: Error) => ({ error })
  render = () => (this.state.error ? <Empty title="No 3D View">{this.state.error.message}</Empty> : this.props.children)
}
