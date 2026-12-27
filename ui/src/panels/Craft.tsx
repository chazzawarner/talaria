import { lazy, Suspense } from 'react'
import type { Craft as Body, P, Push, Shape } from '../scene'
import { Arrow, Lander, Part, Solid, Strut, upright } from './Lander'

/** The models are megabytes, so each is fetched only when a run needs it. */
const BlueGhost = lazy(() => import('./BlueGhost').then((m) => ({ default: m.BlueGhost })))
const ClearSpace = lazy(() => import('./ClearSpace').then((m) => ({ default: m.ClearSpace })))
const Proba = lazy(() => import('./ClearSpace').then((m) => ({ default: m.Proba })))
const Perseverance = lazy(() => import('./SkyCrane').then((m) => ({ default: m.Perseverance })))
const SkyCrane = lazy(() => import('./SkyCrane').then((m) => ({ default: m.SkyCrane })))
const Dragon = lazy(() => import('./Dragon').then((m) => ({ default: m.Dragon })))
const Orion = lazy(() => import('./Orion').then((m) => ({ default: m.Orion })))
const StarshipWithPort = lazy(() => import('./Orion').then((m) => ({ default: m.StarshipWithPort })))
const Starship = lazy(() => import('./Starship').then((m) => ({ default: m.Starship })))
const StarshipInOrbit = lazy(() => import('./StarshipInOrbit').then((m) => ({ default: m.StarshipInOrbit })))
const Station = lazy(() => import('./Dragon').then((m) => ({ default: m.Station })))

/** One craft at one recorded row, drawn in its own body axes. */
export function Craft({ craft, k }: { craft: Body; k: number }) {
  const at = craft.path[k]
  if (!at) return null
  return <group position={at} quaternion={craft.turn(k)} renderOrder={10}><Look shape={craft.shape} k={k} push={craft.push?.(k)} /></group>
}

export function Look({ shape: s, k, push }: { shape: Shape; k: number; push?: Push }) {
  if (s.kind === 'lander') return <Lander radius={s.radius} height={s.height} push={push} />
  if (s.kind === 'legged') return <Legged shape={s} stroke={s.stroke[k]} push={push} />
  if (s.kind === 'model') return <Suspense>{s.model === 'blue_ghost' ? <BlueGhost shape={s} k={k} /> : s.model === 'crew_dragon' ? <Dragon shape={s} k={k} /> : s.model === 'starship' ? <Starship shape={s} k={k} /> : s.model === 'starship_in_orbit' ? <StarshipInOrbit shape={s} k={k} /> : s.model === 'orion' ? <Orion shape={s} k={k} /> : s.model === 'starship_with_port' ? <StarshipWithPort shape={s} k={k} /> : s.model === 'clearspace_1' ? <ClearSpace shape={s} k={k} /> : s.model === 'proba_1' ? <Proba shape={s} /> : s.model === 'sky_crane' ? <SkyCrane shape={s} k={k} /> : s.model === 'perseverance' ? <Perseverance shape={s} k={k} /> : <Station shape={s} />}</Suspense>
  if (s.kind === 'port') return <Port shape={s} k={k} push={push} />
  return null
}

/** Everything at its recorded size and place, but for the nozzle, which is not recorded. */
function Legged({ shape: { radius, height, soles, footprint, foot }, stroke, push }: { shape: Extract<Shape, { kind: 'legged' }>; stroke?: number[]; push?: Push }) {
  const under = -height / 2
  const nozzle = Math.min(0.5, (soles - height / 2) * 0.45)
  return <>
    <Part id="visual"><mesh rotation={upright}><cylinderGeometry args={[radius * 0.94, radius, height, 8]} /><Solid color="craft" /></mesh></Part>
    <Part id="engine"><mesh rotation={upright} position={[0, 0, under - nozzle / 2]}><cylinderGeometry args={[radius * 0.15, radius * 0.34, nozzle, 16, 1, true]} /><Solid color="craft-dark" open /></mesh></Part>
    <Part id="legs">{[0, 1, 2, 3].map((i) => {
      const z = foot - soles + (stroke?.[i] ?? 0)
      return (
        <group key={i} rotation={[0, 0, (i * Math.PI) / 2]}>
          <Strut from={[radius * 0.9, 0, height * 0.1]} to={[footprint, 0, z]} width={0.06} />
          <Strut from={[radius * 0.9, 0, under * 0.9]} to={[footprint * 0.96, 0, z + 0.1]} width={0.04} />
          <mesh position={[footprint, 0, z]}><sphereGeometry args={[foot, 14, 10]} /><Solid color="craft" /></mesh>
        </group>
      )
    })}</Part>
    {push && <Arrow from={[0, 0, under - nozzle]} push={push} long={height * 1.2} thick={0.06} />}
  </>
}

/** Cylinders are made along y; these lie along x. */
const lying: P = [0, 0, -Math.PI / 2]
function Port({ shape: { radius, half, port, ring }, k, push }: { shape: Extract<Shape, { kind: 'port' }>; k: number; push?: Push }) {
  const side = Math.sign(port)
  const collar = Math.max(0.05, Math.abs(port) - half)
  const reach = ring?.reach[k]
  const start = push && (push.dir.map((v) => v * Math.min(half / Math.max(Math.abs(push.dir[0]), 1e-9), radius / Math.max(Math.hypot(push.dir[1], push.dir[2]), 1e-9))) as P)
  return <>
    <Part id="visual"><mesh rotation={lying}><cylinderGeometry args={[radius, radius, half * 2, 20]} /><Solid color="craft" /></mesh></Part>
    <Part id="port"><mesh rotation={lying} position={[side * (half + collar / 2), 0, 0]}><cylinderGeometry args={[radius * 0.4, radius * 0.4, collar, 20]} /><Solid color="craft-dark" /></mesh></Part>
    {ring && reach !== undefined && <Part id="mechanism">
      <mesh rotation={[0, Math.PI / 2, 0]} position={[reach - 0.05, 0, 0]}><torusGeometry args={[ring.radius, 0.05, 10, 32]} /><Solid color={ring.latched[k] ? 'limit' : 'craft'} /></mesh>
      {[0, 1, 2].map((i) => { const [y, z] = [Math.cos((i * 2 * Math.PI) / 3), Math.sin((i * 2 * Math.PI) / 3)]; return <Strut key={i} from={[port, y * ring.radius * 0.8, z * ring.radius * 0.8]} to={[reach - 0.05, y * ring.radius, z * ring.radius]} width={0.03} /> })}
    </Part>}
    {push && start && <Arrow from={start} push={push} long={half} thick={0.08} />}
  </>
}
