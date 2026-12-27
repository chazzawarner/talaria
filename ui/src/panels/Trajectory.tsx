import { Line, OrbitControls } from '@react-three/drei'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Component, lazy, Suspense, useEffect, useImperativeHandle, useMemo, useRef, useState, type MouseEvent, type PointerEvent, type ReactNode, type RefObject } from 'react'
import type { Line2, LineGeometry } from 'three-stdlib'
import { CanvasTexture, DoubleSide, Quaternion, Vector3 } from 'three'
import { Button, Empty, Tag } from '../design/components'
import { Icon } from '../design/Icon'
import { token, useTheme } from '../design/theme'
import { precise, titled } from '../format'
import type { RunRecord } from '../record'
import { type P, type Scene, sceneOf } from '../scene'
import { signals, stateOf } from '../signals'
import { hover, seek, useStore } from '../store'
import { axes } from '../units'
import { Craft } from './Craft'
import { Arrow } from './Lander'
import { State, useTip } from './State'

/** Its images are megabytes, so they are fetched only when a run needs them. */
const Moon = lazy(() => import('./Moon').then((m) => ({ default: m.Moon })))
const Starbase = lazy(() => import('./Starbase').then((m) => ({ default: m.Starbase })))
const Jezero = lazy(() => import('./Jezero').then((m) => ({ default: m.Jezero })))
const Earth = lazy(() => import('./Earth').then((m) => ({ default: m.Earth })))

const ANGLE: P = [0.75, -1, 0.42]
/** What the buttons outside the canvas can ask of the camera inside it. */
type Rig = { reset: () => void; zoom: (by: number) => void; from: (d: P) => void }

/** Positions are drawn in the recorded frame, in metres. `scene.ts` says what each kind of run puts here. */
export function Trajectory({ record: r, panel }: { record: RunRecord; panel: string }) {
  const theme = useTheme()
  const rig = useRef<Rig>(null)
  const gizmo = useRef<HTMLDivElement>(null)
  const listsFailures = useStore((s) => s.failuresIn === panel)
  const root = useRef<HTMLDivElement>(null)
  const layer = useRef<HTMLDivElement>(null)
  const scene = useMemo(() => sceneOf(r), [r])
  const site = scene?.site
  // In a real place there is something to see close by, and from afar only a line.
  const [follow, setFollow] = useState(!!site)
  useEffect(() => { if (site) setFollow(true) }, [site])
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
  if (!scene) return <Empty title="No Path To Draw">This view does not know where the craft is in this kind of record. Its signals and checks are still shown.</Empty>
  const failed = listsFailures ? r.checks.filter((c) => !c.passed) : []
  const flown = scene.craft[0]!.path.length > 0
  const row = (color: string, text: string, height: number) => <li><i className="key" style={{ background: `var(--${color})`, height }} />{text}</li>
  return (
    <div ref={root} data-theme={site && 'dark'} className={`trajectory ${tip ? 'aiming' : ''} ${site ? 'space' : ''}`} onPointerMove={move} onPointerLeave={leave} onPointerDownCapture={(e) => { pressed.current = [e.clientX, e.clientY] }} onClick={click}>
      <NoWebGL>
        <Labels record={r} scene={scene} layer={layer} />
        <Canvas key={theme + scene.up + site?.name} flat shadows={site && 'percentage'} gl={{ logarithmicDepthBuffer: !!site }} frameloop="demand" dpr={[1, 2]} camera={{ fov: 35, up: [0, 0, scene.up], near: scene.size / 20000, far: scene.size * 40, ...(site && { near: 0.05, far: 1e7 }) }}>
          <Camera rig={rig} follow={follow} scene={scene} />
          {site && <Suspense><Ground scene={scene} /></Suspense>}
          {scene.ground && <group rotation={[0, scene.ground.slope, scene.ground.downhill ?? 0, 'ZYX']}><Grid size={scene.size} /><NearGround /></group>}
          {scene.orbitPlane && <group rotation={[Math.PI / 2, 0, 0]}><Grid size={scene.size * 1.4} /></group>}
          {scene.glideHalfAngleDeg !== undefined && <GlideSlope angle={scene.glideHalfAngleDeg} size={scene.size} top={scene.top} />}
          {scene.corridor && <CorridorNow of={scene.corridor} />}
          {flown && scene.sites && <Sites scene={scene} />}
          {flown && <Flight scene={scene} />}
          <Place layer={layer} gizmo={gizmo} tall={scene.craft[0]!.tall} />
          <Picker pick={pick} scene={scene} />
        </Canvas>
      </NoWebGL>
      <ul className="legend">
        {flown && <>
          {row('flown', 'Flown', 3)}
          {scene.plan.length > 0 && row('plan', 'Plan', 6)}
          {scene.plans && <>
            {row('plan', 'Current Plan', 6)}
            <li title="Where guidance meant to go before it planned again"><i className="key" style={{ background: 'var(--plan)', height: 1 }} />Earlier Plans</li>
          </>}
          {scene.planDots.length > 0 && <li title="The plan's own points. Nothing is drawn between them"><DotsIcon />Plan</li>}
          {scene.pushLabel && <li title={scene.pushNote}><i className="key" style={{ background: 'var(--force)', height: 3 }} />{scene.pushLabel}</li>}
          {scene.craft.map((c) => <li key={c.label} title={c.tagNote}>{c.shape.kind === 'point' ? <i className="key dot" /> : c.shape.kind === 'port' ? <PortIcon turned={c.shape.port < 0} /> : c.shape.kind === 'model' && c.shape.model.startsWith('starship') ? <ShipIcon /> : c.shape.kind === 'model' && c.shape.model === 'clearspace_1' ? <ClawIcon /> : c.shape.kind === 'model' && c.shape.model === 'proba_1' ? <BoxIcon /> : c.shape.kind === 'model' && c.shape.model === 'sky_crane' ? <CraneIcon /> : c.shape.kind === 'model' && c.shape.model === 'perseverance' ? <RoverIcon /> : c.shape.kind === 'model' && c.shape.model !== 'blue_ghost' ? <PortIcon turned={c.shape.model !== 'iss'} /> : <LanderIcon />}{c.label} {c.tag && <Tag>{c.tag}</Tag>}</li>)}
        </>}
        {scene.glideHalfAngleDeg !== undefined && <li><MeshIcon color="limit" />Glide Slope</li>}
        {scene.liquidNote && ['Oxygen', 'Methane'].map((name, i) => <li key={name} title={scene.liquidNote}><i className="key" style={{ background: `var(--axis-${i + 1})`, height: 6 }} />{name}</li>)}
        {scene.ropeNote && <li title={scene.ropeNote}><i className="key" style={{ background: 'var(--text-dim)', height: 2 }} />Bridles</li>}
        {scene.latchNote && <li title={scene.latchNote}><i className="key" style={{ background: 'var(--limit)', height: 3 }} />Latched</li>}
        {site?.name === 'blue_ghost_m1' && <li title="NASA's Lunar Reconnaissance Orbiter Camera images and heights of the real place. Stones and pits under a metre are too small for them and are invented, and so is the dust. Images: NASA/GSFC/Arizona State University"><MeshIcon color="text-dim" />Mare Crisium <Tag>Fine Detail Invented</Tag></li>}
        {site?.name === 'earth_orbit' && <li title={`The ground is NASA's Blue Marble image. The clouds, where the sun is and which way the craft pass over the ground are invented${scene.craft.some((c) => c.shape.kind === 'model' && c.shape.model === 'iss') ? ". So is how the station's solar arrays and radiators are turned" : ''}`}><MeshIcon color="text-dim" />Earth <Tag>Light And Clouds Invented</Tag></li>}
        {site?.name === 'starbase' && <li title="The ground is an aerial photograph of Starbase from October 2024 (USDA) and a satellite image (USGS). The tower's outline and height are from a map and pictures of it; its details, the launch mount and the haze are invented. The sun is where it was for the photograph. On the day it was cloudy"><MeshIcon color="text-dim" />Starbase <Tag>Light And Detail Invented</Tag></li>}
        {site?.name === 'jezero' && <li title="Images and heights of the real place from NASA's Mars Reconnaissance Orbiter, made into maps by the U.S. Geological Survey. The images are grey, so the colours are judged by eye. Stones and ripples under 25 cm, the haze and the dust are invented. The sun is where it was. Images: NASA/JPL-Caltech/University of Arizona and NASA/JPL-Caltech/MSSS"><MeshIcon color="text-dim" />Jezero Crater <Tag>Colour And Fine Detail Invented</Tag></li>}
        {scene.corridor && <li title="The chaser closes in only while the middle of its ring is inside"><MeshIcon color="limit" />Approach Corridor</li>}
        {flown && scene.aim && <li title="The place in space this phase of the flight is heading for"><i className="mark aim" />Aim Point</li>}
        {flown && scene.sites && <li><i className="mark site" />Landing Site</li>}
        {flown && scene.sites && scene.sites.length > 1 && <li title="Where it was going to land before guidance moved it"><i className="mark before" />Earlier Landing Site</li>}
        {flown && scene.landing && <li title="It must come to rest inside this"><svg className="swatch" viewBox="0 0 16 12" aria-hidden><ellipse className="outline" cx="8" cy="6" rx="7" ry="4.5" /></svg>Landing Circle, {precise(scene.landing.radius)} m</li>}
        {scene.orbitPlane && <li><MeshIcon color="text-faint" />Orbit Plane</li>}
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
      {tip && <State all={stateOf(all, tip.craft)} time={r.time} k={tip.k} x={tip.x} y={tip.y} />}
      {!flown && <div className="overlay"><Empty title="Nothing Was Flown">{r.guidance?.message}</Empty></div>}
    </div>
  )
}
const CorridorNow = ({ of }: { of: NonNullable<Scene['corridor']> }) => <Corridor of={of} k={useStore((s) => s.k)} />
type Hit = { k: number; craft?: string }
type Pick = (x: number, y: number) => Hit | undefined

/** The real place round the row on show. */
function Ground({ scene }: { scene: Scene }) {
  const k = useStore((s) => s.k)
  const [site, craft] = [scene.site!, scene.craft[0]!]
  if (site.name === 'earth_orbit') return <Earth radius={site.radius} orbit={site.orbit} round={site.round[k] ?? 0} on={eye(craft, k) ?? [0, 0, 0]} />
  if (site.name === 'starbase') return <Starbase bearing={site.bearing} rail={site.rail} along={site.along} give={site.give[k] ?? []} on={eye(craft, k) ?? [0, 0, 0]} />
  if (site.name === 'jezero') return <Jezero radius={site.radius} stage={craft.path[k] ?? [0, 0, 0]} firing={site.firing(k)} k={k} on={eye(craft, k) ?? [0, 0, 0]} />
  return <Moon radius={site.radius} craft={craft.path[k]} altitude={site.altitude[k] ?? 0} firing={site.firing(k)} k={k} />
}

/** Where the camera looks when it follows a craft. */
function eye(c: Scene['craft'][number], k: number): P | undefined {
  const at = c.path[k]
  const from = typeof c.eye === 'function' ? c.eye(k) : c.eye
  return at && from ? new Vector3(...from).applyQuaternion(c.turn(k)).add(new Vector3(...at)).toArray() : at
}

/** A surface is keyed by a patch of mesh, so it is not read as a line. */
export const MeshIcon = ({ color }: { color: string }) => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M4 1h11l-3 10H1zM9.5 1l-3 10M2.5 6h11" fill="none" stroke={`var(--${color})`} strokeWidth="1.2" /></svg>
const DotsIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden>{[2.5, 8, 13.5].map((x) => <circle key={x} cx={x} cy="6" r="2" fill="var(--plan)" />)}</svg>
const LanderIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M5 2h6l1 5H4z" fill="var(--craft)" /><path d="M4.5 6 2 11M11.5 6 14 11" stroke="var(--craft)" strokeWidth="1.4" /></svg>

const ShipIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M8 0c1.4 1 2 2.4 2 4v7H6V4c0-1.6.6-3 2-4z" fill="var(--craft)" /><path d="M6 7 4 9v2h2zM10 7l2 2v2h-2z" fill="var(--craft-dark)" /></svg>
const ClawIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M1 2h5v8H1z" fill="var(--craft)" /><path d="M6 3l3-2h4l1.5 2M6 9l3 2h4l1.5-2" fill="none" stroke="var(--craft)" strokeWidth="1.4" /></svg>
const CraneIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M2 3h12v3H2z" fill="var(--craft)" /><path d="M3 6 2 9M13 6l1 3" stroke="var(--craft-dark)" strokeWidth="2" /><path d="M8 6v5" stroke="var(--craft)" /></svg>
const RoverIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M3 4h9v3H3zM10 1h3v2h-1v2h-1V3h-1z" fill="var(--craft)" />{[3, 8, 13].map((x) => <circle key={x} cx={x} cy="9.5" r="1.8" fill="var(--craft-dark)" />)}</svg>
const BoxIcon = () => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><path d="M3 2h10v8H3z" fill="var(--craft)" /><path d="M6.3 2v8M9.7 2v8" stroke="var(--craft-dark)" strokeWidth="1.2" /></svg>
const PortIcon = ({ turned }: { turned: boolean }) => <svg className="swatch" viewBox="0 0 16 12" aria-hidden><g transform={turned ? 'matrix(-1 0 0 1 16 0)' : undefined}><path d="M1 2h10v8H1z" fill="var(--craft)" /><path d="M11 4h3v4h-3z" fill="var(--craft-dark)" /></g></svg>

/** Finds what is under the pointer: a craft first, then the nearest recorded row on the first one's path. */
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
    for (const c of scene.craft) {
      const now = c.path[k]
      if (!now) continue
      const [a, b] = c.spine.map((p) => screen(new Vector3(...p).applyQuaternion(c.turn(k)).add(new Vector3(...now))))
      if (a && b && near(a, b)[0] < Math.max(16, Math.hypot(b[0] - a[0], b[1] - a[1]) * (c.girth ?? 0.6))) return { k, craft: c.key }
    }
    const flown = scene.craft[0]!.path
    let best: [number, number] = [12, -1]
    let a = flown[0] && screen(new Vector3(...flown[0]))
    for (let i = 1; i < flown.length; i++) {
      const b = screen(new Vector3(...flown[i]!))
      const [d, f] = near(a, b)
      if (d < best[0]) best = [d, f < 0.5 ? i - 1 : i]
      a = b
    }
    return best[1] < 0 ? undefined : { k: best[1], craft: scene.craft[0]!.key }
  }, [camera, size, scene])
  return null
}

function Camera({ rig, follow, scene }: { rig: RefObject<Rig | null>; follow: boolean; scene: Scene }) {
  const { camera, invalidate, size } = useThree()
  const controls = useRef<{ target: Vector3; update: () => void }>(null)
  const k = useStore((s) => s.k)
  const now = useMemo(() => eye(scene.craft[0]!, k), [scene, k])
  const before = useRef(false)
  const { site } = scene
  const tall = (site ? scene.craft[0]!.tall : Math.max(...scene.craft.map((c) => c.tall))) || scene.size / 100
  const closest = Math.min(tall * (site ? 1.1 : 5), scene.size)
  const narrow = size.width < size.height
  /** Puts the camera at an offset from what it looks at. */
  const place = (target: Vector3, offset: Vector3) => {
    camera.position.copy(target).add(offset)
    controls.current!.target.copy(target)
    controls.current!.update()
    invalidate()
  }
  const offset = () => camera.position.clone().sub(controls.current!.target)
  const reset = () => place(new Vector3(...scene.centre), new Vector3(ANGLE[0], ANGLE[1] * scene.up, ANGLE[2] * scene.up).setLength(scene.size * (narrow ? 3.4 : 2.9)))
  useImperativeHandle(rig, () => ({
    reset,
    zoom: (by) => place(controls.current!.target.clone(), offset().setLength(Math.min(scene.size * 12, Math.max(closest, offset().length() * by)))),
    from: (d) => place(controls.current!.target.clone(), new Vector3(...d).setLength(offset().length())),
  }))
  // A run of the same shape keeps the view, so two runs can be compared by switching between them.
  useEffect(reset, [scene.centre.join(), scene.size, scene.up, camera])
  useEffect(() => {
    const entered = follow && !before.current
    before.current = follow
    if (!follow || !now) return
    const at = new Vector3(...now)
    // Up is away from the middle of the Moon, which is not the site's up from hundreds of kilometres off.
    if (site?.name === 'blue_ghost_m1') camera.up.set(now[0], now[1], now[2] + site.radius).normalize()
    // On the Moon, from the south and a little above, where the sun is to one side. In orbit, from beside the path on the sunny side. At Starbase, from beside the arms. On Mars, from the sunny side, far enough to see both craft with the bridles out.
    place(at, !entered ? offset() : site?.name === 'earth_orbit' ? new Vector3(0.3, -1, -0.3).setLength(tall * (scene.craft[0]!.away ?? 2.3)) : site?.name === 'starbase' ? new Vector3(-0.75, -1, 0.12).setLength(tall * 2.9) : site?.name === 'jezero' ? new Vector3(-0.9, -1, 0.1).setLength(tall * 6.5) : site ? new Vector3(-0.42, -1, 0.16).applyQuaternion(new Quaternion().setFromUnitVectors(new Vector3(0, 0, 1), camera.up)).setLength(tall * 3.4) : offset().clampLength(0, tall * 11))
  }, [follow, now, scene])
  // Near the ground, stay above it.
  const low = site?.name === 'starbase' && now && now[2] < 400 ? 1.62 : site?.name === 'blue_ghost_m1' && (site.altitude[k] ?? 0) < 300 ? 1.5 : site?.name === 'jezero' && now && now[2] < 300 ? 1.56 : Math.PI
  return <OrbitControls ref={controls as never} makeDefault enableDamping={false} enablePan={!follow} maxPolarAngle={low} minDistance={closest} maxDistance={scene.size * 12} />
}

export function Grid({ size, color = 'line' }: { size: number; color?: string }) {
  const step = 10 ** Math.floor(Math.log10(size)) / 2
  const half = Math.ceil(size / step) * step * 0.75
  const n = Math.round(half / step)
  const points = useMemo(() => {
    const out: P[] = []
    for (let i = -n; i <= n; i++) out.push([i * step, -n * step, 0], [i * step, n * step, 0], [-n * step, i * step, 0], [n * step, i * step, 0])
    return out
  }, [n, step])
  return <Line points={points} segments color={token(color)} lineWidth={1} />
}

/** Five-metre squares round the target, to judge the lander's size by. From far off they would only be a smudge. */
export function NearGround() {
  const grid = useRef<Line2>(null)
  useFrame(({ camera }) => { grid.current!.visible = camera.position.length() < 400 })
  const points = useMemo(() => Array.from({ length: 21 }, (_, i) => (i - 10) * 5).flatMap((v): P[] => [[v, -50, 0], [v, 50, 0], [-50, v, 0], [50, v, 0]]), [])
  return <Line ref={grid as never} points={points} segments color={token('line')} lineWidth={1} />
}

/** The recorded limit as a shape: a cone with its point on the target. */
export function GlideSlope({ angle, size, top, lit }: { angle: number; size: number; top: number; lit?: boolean }) {
  const { rings, spokes } = useMemo(() => {
    const slope = Math.tan((angle * Math.PI) / 180)
    const height = Math.min(top, (size * 0.9) / slope) // A shallow limit would otherwise fill the view.
    const around = (z: number, i: number, n: number): P => [z * slope * Math.cos((2 * Math.PI * i) / n), z * slope * Math.sin((2 * Math.PI * i) / n), z]
    return {
      rings: [0.25, 0.5, 0.75, 1].map((f) => Array.from({ length: 97 }, (_, i) => around(height * f, i, 96))),
      spokes: Array.from({ length: 16 }, (_, i) => [[0, 0, 0] as P, around(height, i, 16)]).flat(),
    }
  }, [angle, size, top])
  const color = token(lit ? 'focus' : 'limit')
  return <>
    {rings.map((points, i) => <Line key={i} points={points} color={color} lineWidth={lit ? 2.4 : 1.2} transparent opacity={lit ? 1 : 0.6} />)}
    <Line points={spokes} segments color={color} lineWidth={lit ? 1.6 : 1} transparent opacity={lit ? 0.7 : 0.28} />
  </>
}

/** The cone a craft must be inside to come closer, on the port it opens from. It opens along -x. */
export function Corridor({ of: c, k, lit }: { of: NonNullable<Scene['corridor']>; k: number; lit?: boolean }) {
  const { rings, sides } = useMemo(() => {
    const on = (x: number, i: number, n: number): P => { const [w, a] = [c.radius + c.slope * x, (2 * Math.PI * i) / n]; return [c.from[0] - x, c.from[1] + w * Math.cos(a), c.from[2] + w * Math.sin(a)] }
    return { rings: [0, 0.25, 0.5, 0.75, 1].map((f) => Array.from({ length: 49 }, (_, i) => on(f * c.long, i, 48))), sides: Array.from({ length: 12 }, (_, i) => [on(0, i, 12), on(c.long, i, 12)]).flat() }
  }, [c])
  const at = c.on.path[k]
  if (!at) return null
  const color = token(lit ? 'focus' : 'limit')
  return <group position={at} quaternion={c.on.turn(k)}>
    {rings.map((points, i) => <Line key={i} points={points} color={color} lineWidth={lit ? 2.4 : 1.4} transparent opacity={lit ? 1 : 0.75} />)}
    <Line points={sides} segments color={color} lineWidth={lit ? 1.6 : 1} transparent opacity={lit ? 0.8 : 0.4} />
  </group>
}

/** Where it is to land now, how near it must come, and the way the site has moved. */
function Sites({ scene }: { scene: Scene }) {
  const k = useStore((s) => s.k)
  const canvas = useThree((s) => s.gl.domElement)
  const sites = scene.sites!.filter((s) => s.k <= k)
  const { at } = sites.at(-1)!
  const { landing } = scene
  const circle = useMemo(() => landing && Array.from({ length: 65 }, (_, i): P => {
    const [x, y] = [landing.radius * Math.cos((i * Math.PI) / 32), landing.radius * Math.sin((i * Math.PI) / 32)]
    return [at[0] + x, at[1] + y, at[2] + (at[0] + x) * landing.rises[0] + (at[1] + y) * landing.rises[1] + 0.03]
  }), [landing, at])
  const color = token('limit', canvas)
  return <>
    {circle && <Line points={circle} color={color} lineWidth={2} transparent depthTest={false} renderOrder={4} />}
    {sites.slice(1).map((s, i) => <Line key={s.k} points={[sites[i]!.at, s.at]} color={color} lineWidth={2} dashed dashSize={s.moved / 16} gapSize={s.moved / 24} transparent depthTest={false} renderOrder={4} />)}
  </>
}

/** Labels are ordinary page elements above the canvas. Each carries its position in the scene. */
export const Label = ({ at, kind, children }: { at: P; kind: string; children?: ReactNode }) => (
  <span className={`label-3d ${kind}`} data-at={at.join()}><i>{kind === 'end' && <Icon name="cross" />}</i>{children}</span>
)

function Labels({ record: r, scene, layer }: { record: RunRecord; scene: Scene; layer: RefObject<HTMLDivElement | null> }) {
  const k = useStore((s) => s.k)
  const { path, shape } = scene.craft[0]!
  const now = path[k]
  const over = useStore((s) => s.hover)
  const ghost = over === undefined || over === k ? undefined : path[over]
  const point = shape.kind === 'point'
  const sites = scene.sites?.filter((s) => s.k <= k)
  const aim = scene.aim?.(k)
  return (
    <div className="labels" ref={layer} data-testid="viewport-time" data-time={r.time[k]}>
      {sites?.map((s, i) => { const last = i === sites.length - 1; return <Label key={s.k} at={s.at} kind={last ? 'target site' : 'target before'}>{last && i > 0 && `Site Moved ${s.moved.toFixed(0)} m`}</Label> })}
      {aim && <Label at={aim} kind="aim" />}
      {!sites && scene.target && (point || !now || k < r.time.length - 1) && <Label at={scene.target} kind="target">{point && 'Target'}</Label>}
      {!path.length && scene.start && <Label at={scene.start} kind="start">Start</Label>}
      {!r.verdict.passed && path.length > 0 && <Label at={path.at(-1)!} kind="end" />}
      {ghost && <Label at={ghost} kind="ghost" />}
      {now && <Label at={now} kind="now" />}
      {scene.craft.slice(1).map((c) => c.shape.kind === 'point' && c.path[k] && <Label key={c.label} at={c.path[k]} kind="far" />)}
    </div>
  )
}

const AXES = [0, 1, 2].flatMap((i) => [1, -1].map((sign) => ({ i, sign, d: [0, 1, 2].map((j) => (i === j ? sign : 0)) as P })))
const OPPOSITE = ['West', 'South', 'Down']
/** What the letters stand for, where the frame gives them a meaning. */
const LVLH = [['Along The Path', 'Back Along The Path'], ['Against The Orbit Axis', 'Along The Orbit Axis'], ['Towards The Planet', 'Away From The Planet']]

/** Which way the axes point, and a way to look along each of them. */
function Gizmo({ box, frame, onPick }: { box: RefObject<HTMLDivElement | null>; frame: string; onPick: (d: P) => void }) {
  const enu = frame.endsWith('_enu')
  const name = (i: number, sign: number) => (sign > 0 ? axes(frame)[i]! : enu ? OPPOSITE[i]! : `−${axes(frame)[i]}`)
  const about = (i: number, sign: number) => `View From ${name(i, sign)}${frame === 'LVLH_ROTATING' ? `, ${LVLH[i]![sign > 0 ? 0 : 1]}` : ''}`
  return (
    <div className="gizmo" ref={box} role="group" aria-label="View Direction">
      <svg viewBox="-46 -46 92 92" aria-hidden>{[0, 1, 2].map((i) => <line key={i} stroke={`var(--axis-${i + 1})`} strokeWidth="2" />)}</svg>
      {AXES.map(({ i, sign, d }) => (
        <button type="button" key={name(i, sign)} className={sign > 0 ? '' : 'back'} data-at={d.join()} style={{ background: `var(--axis-${i + 1})` }} aria-label={about(i, sign)} title={about(i, sign)}
          onClick={() => onPick(i === 2 ? [0, -0.001, sign] : d)}>{sign > 0 && name(i, 1)[0]}</button>
      ))}
    </div>
  )
}

/** Moves the labels to where the camera sees their positions, whenever the scene is drawn. */
export function Place({ layer, gizmo, tall = 0 }: { tall?: number; layer: RefObject<HTMLDivElement | null>; gizmo?: RefObject<HTMLDivElement | null> }) {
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
    const lines = gizmo?.current?.querySelectorAll('line')
    gizmo?.current?.querySelectorAll('button').forEach((el, n) => {
      const v = new Vector3(...(el.dataset.at!.split(',').map(Number) as P)).applyQuaternion(turn).multiplyScalar(34)
      el.style.transform = `translate(${v.x}px, ${-v.y}px)`
      el.style.zIndex = String(Math.round(v.z) + 40)
      if (n % 2 === 0) { lines![n / 2]!.setAttribute('x2', String(v.x)); lines![n / 2]!.setAttribute('y2', String(-v.y)) }
    })
  })
  return null
}

/** The plan being flown, over those it replaced. Each runs from where it began to where it meant to end. */
function Plans({ plans, color }: { plans: NonNullable<Scene['plans']>; color: string }) {
  const now = useStore((s) => plans.at(s.k))
  return plans.paths.slice(0, now + 1).map((points, i) => i === now
    ? <Line key={i} points={points} color={color} lineWidth={7} transparent opacity={0.6} depthWrite={false} renderOrder={1} />
    : <Line key={`${i} before`} points={points} color={color} lineWidth={1.2} transparent opacity={0.6} depthWrite={false} renderOrder={1} />)
}

function Flight({ scene }: { scene: Scene }) {
  const k = useStore((s) => s.k)
  const over = useStore((s) => s.hover)
  const past = useRef<Line2>(null)
  const invalidate = useThree((s) => s.invalidate)
  useEffect(() => {
    if (past.current) (past.current.geometry as LineGeometry).instanceCount = k
    invalidate()
  }, [k, over, scene, invalidate])
  const canvas = useThree((s) => s.gl.domElement)
  const ink = (name: string) => token(name, canvas)
  const [first, ...others] = scene.craft
  const { path } = first!
  const now = path[k]
  if (!now) return null
  return <>
    {scene.plan.length > 1 && <Line points={scene.plan} color={ink('plan')} lineWidth={7} transparent opacity={0.45} depthWrite={false} renderOrder={1} />}
    {scene.plans && <Plans plans={scene.plans} color={ink('plan')} />}
    {scene.planDots.length > 0 && <Dots at={scene.planDots} />}
    {path.length > 1 && <>
      <Line points={path} color={ink('flown')} lineWidth={1.2} transparent depthWrite={false} opacity={0.7} renderOrder={2} />
      <Line ref={past as never} points={path} color={ink('flown')} lineWidth={2.6} transparent depthTest={!!scene.site} depthWrite={false} renderOrder={3} />
    </>}
    {others.map((c) => c.path.length > 1 && <Line key={c.label} points={c.path} color={ink('flown')} lineWidth={1.2} transparent depthWrite={false} opacity={0.7} renderOrder={2} />)}
    {scene.burns.map((b) => <group key={b.k} position={b.at}><Arrow from={[0, 0, 0]} push={b} long={scene.size * 0.16} thick={scene.size * 0.0035} /></group>)}
    {scene.ground && <Below at={now} slope={scene.ground.slope} downhill={scene.ground.downhill} footprint={first!} touching={!!first!.touching?.(k)} />}
    {!scene.site && <><ambientLight intensity={1.3} /><directionalLight position={[-1, -2 * scene.up, 3 * scene.up]} intensity={2.4} /></>}
    {scene.craft.map((c) => <Craft key={c.label} craft={c} k={k} />)}
  </>
}

/** Marks of the same size from anywhere. A cross is for a failure, so that it never rests on colour alone. */
export function Dots({ at, color = 'plan', cross = false, size = 8, over = false }: { at: P[]; color?: string; cross?: boolean; size?: number; over?: boolean }) {
  const positions = useMemo(() => new Float32Array(at.flat()), [at])
  const round = useMemo(() => {
    const c = Object.assign(document.createElement('canvas'), { width: 32, height: 32 })
    const pen = c.getContext('2d')!
    pen.fillStyle = pen.strokeStyle = 'white'
    pen.lineWidth = 7
    if (cross) { pen.moveTo(4, 4); pen.lineTo(28, 28); pen.moveTo(28, 4); pen.lineTo(4, 28); pen.stroke() }
    else { pen.arc(16, 16, 15, 0, 2 * Math.PI); pen.fill() }
    return new CanvasTexture(c)
  }, [cross])
  return <points key={at.length} renderOrder={over ? 21 : 4}><bufferGeometry><bufferAttribute attach="attributes-position" args={[positions, 3]} /></bufferGeometry><pointsMaterial color={token(color)} size={size} map={round} sizeAttenuation={false} transparent depthTest={!over} depthWrite={false} /></points>
}

/** Where the craft is over the ground, straight down: a shadow in the air, a ring once it touches. */
function Below({ at, slope, downhill = 0, footprint: { shape }, touching }: { at: P; slope: number; downhill?: number; footprint: Scene['craft'][number]; touching: boolean }) {
  const wide = shape.kind === 'legged' ? shape.footprint : shape.kind === 'lander' ? shape.radius * 1.6 : 1
  const ground = -(at[0] * Math.cos(downhill) + at[1] * Math.sin(downhill)) * Math.tan(slope)
  return <>
    <Line points={[at, [at[0], at[1], ground]]} color={token('text-faint')} lineWidth={1} />
    <mesh position={[at[0], at[1], ground]} rotation={[0, slope, downhill, 'ZYX']} renderOrder={5}>
      {touching ? <ringGeometry args={[wide * 1.1, wide * 1.22, 40]} /> : <circleGeometry args={[wide * 0.75, 32]} />}
      <meshBasicMaterial color={token('text-dim')} transparent opacity={touching ? 0.75 : 0.28} depthTest={false} side={DoubleSide} />
    </mesh>
  </>
}

export class NoWebGL extends Component<{ children: ReactNode }, { error?: Error }> {
  state: { error?: Error } = {}
  static getDerivedStateFromError = (error: Error) => ({ error })
  render = () => (this.state.error ? <Empty title="No 3D View">{this.state.error.message}</Empty> : this.props.children)
}
