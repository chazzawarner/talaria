import { Line, OrbitControls } from '@react-three/drei'
import { Canvas, useThree } from '@react-three/fiber'
import { useEffect, useImperativeHandle, useMemo, useRef, useState, type RefObject } from 'react'
import { BufferAttribute, BufferGeometry, DoubleSide, Vector3 } from 'three'
import type { Campaign, Corridor, Zone } from '../campaign'
import { Button } from '../design/components'
import { Icon } from '../design/Icon'
import { token, useTheme } from '../design/theme'
import { precise } from '../format'
import type { P } from '../scene'
import { Dots, GlideSlope, Grid, NearGround, NoWebGL } from './Trajectory'

type Rig = { zoom: (by: number) => void }
type View = 'flight' | 'landing'
const AROUND = 48
const percent = (v: number) => `${precise(v * 100)}%`

/** The ellipse across the path at each recorded point, joined to the next. Its size is the library's. */
function tube(centre: P[], semi: [P, P][]) {
  const at = new Float32Array(centre.length * AROUND * 3)
  const faces: number[] = []
  // An ellipse is the same with either half-width reversed, so each is turned to agree with the last.
  const agree = (v: Vector3, last?: Vector3) => (last && v.dot(last) < 0 ? v.negate() : v)
  let before: [Vector3, Vector3] | undefined
  centre.forEach((c, i) => {
    let [a, b] = semi[i]!.map((v) => new Vector3(...v)) as [Vector3, Vector3]
    // Which is the longer can swap where the two are nearly equal.
    if (before && Math.abs(a.clone().normalize().dot(before[0].clone().normalize())) < Math.SQRT1_2) [a, b] = [b, a]
    a = agree(a, before?.[0])
    b = agree(b, before?.[1])
    before = [a, b]
    for (let j = 0; j < AROUND; j++) {
      const turn = (2 * Math.PI * j) / AROUND
      for (let x = 0; x < 3; x++) at[(i * AROUND + j) * 3 + x] = c[x]! + a.getComponent(x) * Math.cos(turn) + b.getComponent(x) * Math.sin(turn)
      if (i) { const [p, q] = [(i - 1) * AROUND, i * AROUND]; const n = (j + 1) % AROUND; faces.push(p + j, q + j, p + n, p + n, q + j, q + n) }
    }
  })
  const mesh = new BufferGeometry()
  mesh.setAttribute('position', new BufferAttribute(at, 3))
  mesh.setIndex(faces)
  return mesh
}

function Tube({ centre, semi, opacity }: { centre: P[]; semi: [P, P][]; opacity: number }) {
  const mesh = useMemo(() => tube(centre, semi), [centre, semi])
  useEffect(() => () => mesh.dispose(), [mesh])
  return <mesh geometry={mesh} renderOrder={2}><meshBasicMaterial color={token('plan')} transparent opacity={opacity} side={DoubleSide} depthWrite={false} /></mesh>
}

/** The landing zone, on the ground. */
function OnGround({ zone }: { zone: Zone }) {
  return zone.ellipses.map((e) => {
    const [a, b] = e.semi_axes_m
    const turn = (e.angle_deg * Math.PI) / 180
    const points = Array.from({ length: 97 }, (_, i): P => {
      const [x, y] = [a * Math.cos((i * Math.PI) / 48), b * Math.sin((i * Math.PI) / 48)]
      return [zone.centre_m[0] + x * Math.cos(turn) - y * Math.sin(turn), zone.centre_m[1] + x * Math.sin(turn) + y * Math.cos(turn), 0]
    })
    return <Line key={e.chance} points={points} color={token('limit')} lineWidth={2} renderOrder={3} />
  })
}

function Camera({ rig, view, asked, centre, size, zone }: { rig: RefObject<Rig | null>; view: View; asked: number; centre: P; size: number; zone?: Zone }) {
  const { camera, invalidate, size: box } = useThree()
  const controls = useRef<{ target: Vector3; update: () => void }>(null)
  const place = (target: Vector3, offset: Vector3) => {
    camera.position.copy(target).add(offset)
    controls.current!.target.copy(target)
    controls.current!.update()
    invalidate()
  }
  useImperativeHandle(rig, () => ({ zoom: (by) => place(controls.current!.target.clone(), camera.position.clone().sub(controls.current!.target).multiplyScalar(by)) }))
  useEffect(() => {
    const narrow = Math.max(1, box.height / box.width)
    if (view === 'landing' && zone) place(new Vector3(...zone.centre_m, 0), new Vector3(0.3, -1, 1.1).setLength(zone.ellipses.at(-1)!.semi_axes_m[0] * 4.6 * narrow))
    else place(new Vector3(...centre), new Vector3(0.75, -1, 0.42).setLength(size * 2.6 * narrow))
  }, [view, asked, centre, size, zone, camera])
  return <OrbitControls ref={controls as never} makeDefault enableDamping={false} minDistance={0.5} maxDistance={size * 12} />
}

/** A whole campaign in space: the mean path, how far from it the next flight should stray, and where
 *  each one came down. Everything is drawn to scale. */
export function FlightPaths({ campaign: c, corridor }: { campaign: Campaign; corridor: Corridor }) {
  const theme = useTheme()
  const rig = useRef<Rig>(null)
  const [{ view, asked }, look] = useState<{ view: View; asked: number }>({ view: 'flight', asked: 0 })
  // Pressing the same one again puts the camera back.
  const setView = (to: View) => look((s) => ({ view: to, asked: s.asked + 1 }))
  const { centre, size, top } = useMemo(() => {
    const outer = corridor.tubes.at(-1)!.semi
    const reach = corridor.centre.map((_, i) => Math.max(...outer[i]!.map((v) => Math.hypot(...v))))
    const ends = [0, 1, 2].map((x) => [Math.min(0, ...corridor.centre.map((p, i) => p[x]! - reach[i]!)), Math.max(0, ...corridor.centre.map((p, i) => p[x]! + reach[i]!))] as const)
    return { centre: ends.map(([lo, hi]) => (lo + hi) / 2) as P, size: Math.max(1, ...ends.map(([lo, hi]) => hi - lo)), top: ends[2]![1] }
  }, [corridor])
  const ground = c.frame.endsWith('_enu')
  const landed = (passed: boolean) => c.runs.flatMap((r): P[] => (r.landing && r.passed === passed ? [[...r.landing, 0]] : []))
  const [good, bad] = useMemo(() => [landed(true), landed(false)], [c])
  const tubes = [...corridor.tubes].reverse() // The widest first, so that the narrower shows through it.
  return (
    <section className="trajectory paths" aria-label="Flight Paths">
      <NoWebGL>
        <Canvas key={theme} flat frameloop="demand" dpr={[1, 2]} gl={{ logarithmicDepthBuffer: true }} camera={{ fov: 35, up: [0, 0, 1], near: size / 1e5, far: size * 40 }}>
          <Camera rig={rig} view={view} asked={asked} centre={centre} size={size} zone={c.zone} />
          {ground && <><Grid size={size} /><NearGround /></>}
          {c.glideHalfAngleDeg !== undefined && view === 'flight' && <GlideSlope angle={c.glideHalfAngleDeg} size={size} top={top} />}
          {tubes.map((t, i) => <Tube key={t.chance} centre={corridor.centre} semi={t.semi} opacity={i ? 0.4 : 0.22} />)}
          <Line points={corridor.centre} color={token('flown')} lineWidth={2} renderOrder={3} />
          {c.zone && <OnGround zone={c.zone} />}
          {good.length > 0 && <Dots at={good} color="flown" size={view === 'landing' ? 7 : 4} />}
          {bad.length > 0 && <Dots at={bad} color="fail" size={11} cross />}
        </Canvas>
      </NoWebGL>
      <ul className="legend">
        <li><i className="key" style={{ background: 'var(--flown)', height: 2 }} />Mean Path</li>
        {corridor.tubes.map((t, i) => <li key={t.chance} title={`At any one moment, the next flight should be inside this with a chance of ${percent(t.chance)}, if they are normally spread. The chance of staying inside all the way is lower. It holds ${percent(t.inside)} of these flights`}><i className={`key tube ${i ? 'outer' : ''}`} />{percent(t.chance)} of Flights</li>)}
        {c.zone && <li title={`Where the next landing should fall with chances of ${c.zone.ellipses.map((e) => percent(e.chance)).join(', ')}`}><svg className="swatch" viewBox="0 0 16 12" aria-hidden><ellipse className="outline" cx="8" cy="6" rx="7" ry="4.5" /></svg>Landing Zone</li>}
        {good.length > 0 && <li><i className="key dot" />Passed</li>}
        {bad.length > 0 && <li><svg className="swatch" viewBox="0 0 16 12" aria-hidden><path className="missed" d="M4 2l8 8m0 -8l-8 8" /></svg>Failed</li>}
      </ul>
      <div className="views" role="group" aria-label="Camera">
        {c.zone && <div><Button aria-pressed={view === 'flight'} onClick={() => setView('flight')}>Flight</Button><Button aria-pressed={view === 'landing'} onClick={() => setView('landing')}>Landing</Button></div>}
        <div><Button aria-label="Zoom Out" title="Zoom Out" onClick={() => rig.current?.zoom(1.35)}><Icon name="minus" /></Button><Button aria-label="Zoom In" title="Zoom In" onClick={() => rig.current?.zoom(1 / 1.35)}><Icon name="plus" /></Button></div>
      </div>
    </section>
  )
}
