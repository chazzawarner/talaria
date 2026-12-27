import { Line, OrbitControls } from '@react-three/drei'
import { Canvas, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import { Vector3 } from 'three'
import { token, useTheme } from '../design/theme'
import { type Drawing, STANDS_FOR } from '../problem'
import type { P } from '../scene'
import { Craft } from './Craft'
import { Arrow } from './Lander'
import { Corridor, GlideSlope, Grid, Label, MeshIcon, NoWebGL, Place } from './Trajectory'

type Thing = keyof typeof STANDS_FOR

function View({ of: d }: { of: Drawing }) {
  const { camera, size: box, invalidate } = useThree()
  const controls = useRef<{ target: Vector3; update: () => void }>(null)
  useEffect(() => {
    const narrow = Math.max(1, (0.9 * box.height) / box.width)
    controls.current!.target.set(...d.centre)
    camera.position.set(...d.centre).add(new Vector3(0.75, -1 * d.up, 0.42 * d.up).setLength(d.size * (d.craft.length ? 2 : 2.5) * narrow))
    controls.current!.update()
    invalidate()
  }, [d, camera, box.width, box.height, invalidate])
  return <OrbitControls ref={controls as never} enableDamping={false} minDistance={d.size / 20} maxDistance={d.size * 12} />
}

/** A cone about vertical that opens upwards from a point. */
function Cone({ at, angle, long, lit }: { at: P; angle: number; long: number; lit: boolean }) {
  const { rim, sides } = useMemo(() => {
    const [r, h] = [long * Math.sin((angle * Math.PI) / 180), long * Math.cos((angle * Math.PI) / 180)]
    const round = (i: number, n: number): P => [at[0] + r * Math.cos((2 * Math.PI * i) / n), at[1] + r * Math.sin((2 * Math.PI * i) / n), at[2] + h]
    return { rim: Array.from({ length: 49 }, (_, i) => round(i, 48)), sides: Array.from({ length: 8 }, (_, i) => [at, round(i, 8)]).flat() }
  }, [at, angle, long])
  const color = token(lit ? 'focus' : 'limit')
  return <><Line points={rim} color={color} lineWidth={lit ? 2.6 : 1.4} /><Line points={sides} segments color={color} lineWidth={lit ? 1.8 : 1} transparent opacity={lit ? 0.9 : 0.5} /></>
}

function Tube({ from, to, radius, lit }: { from: P; to: P; radius: number; lit: boolean }) {
  const color = token(lit ? 'focus' : 'limit')
  const ring = (x: number) => Array.from({ length: 33 }, (_, i): P => [x, from[1] + radius * Math.cos((i * Math.PI) / 16), from[2] + radius * Math.sin((i * Math.PI) / 16)])
  const sides = [0, 8, 16, 24].flatMap((i) => [ring(from[0])[i]!, ring(to[0])[i]!])
  return <>{[from[0], to[0]].map((x) => <Line key={x} points={ring(x)} color={color} lineWidth={lit ? 3 : 2} />)}<Line points={sides} segments color={color} lineWidth={lit ? 2.4 : 1.4} /></>
}

/** Its surface between the start and the target, as great circles are, not flat. */
function World({ radius, size }: { radius: number; size: number }) {
  const points = useMemo(() => {
    const [n, half] = [8, size * 1.1]
    const on = (x: number, y: number): P => [x, y, Math.sqrt(radius ** 2 - x ** 2 - y ** 2) - radius]
    const out: P[] = []
    for (let i = -n; i <= n; i++) for (let j = -24; j < 24; j++) {
      const [a, b, c] = [(i / n) * half, (j / 24) * half, ((j + 1) / 24) * half]
      out.push(on(a, b), on(a, c), on(b, a), on(c, a))
    }
    return out
  }, [radius, size])
  return <Line points={points} segments color={token('line')} lineWidth={1} />
}

/** The start, the target and the limits, with no flight. What `lit` finds is marked. */
export function ProblemScene({ of: d, lit: paths }: { of: Drawing; lit: string[] }) {
  const theme = useTheme()
  const layer = useRef<HTMLDivElement>(null)
  const lit = (thing: Thing) => paths.some((p) => STANDS_FOR[thing].test(p))
  const arrow = (at: P, v: P, thing: Thing) => {
    const n = Math.hypot(...v)
    return <Arrow over from={at} push={{ dir: v.map((x) => x / n) as P, share: 1 }} long={d.size * 0.14} thick={d.size * 0.0035} color={lit(thing) ? 'focus' : 'flown'} />
  }
  const key = (thing: Thing, height = 3) => <i className="key" style={{ background: `var(--${lit(thing) ? 'focus' : 'flown'})`, height }} />
  const mesh = (thing: Thing) => <MeshIcon color={lit(thing) ? 'focus' : 'limit'} />
  const moves = d.velocity || d.arrival
  return (
    <div className="trajectory">
      <NoWebGL>
        <div className="labels" ref={layer}>
          <Label at={d.start} kind={`start ${lit('start') ? 'lit' : ''}`}>Start</Label>
          {d.target && <Label at={d.target} kind={`target ${lit('target') ? 'lit' : ''}`}>Target</Label>}
        </div>
        <Canvas key={theme + d.up} flat frameloop="demand" dpr={[1, 2]} gl={{ logarithmicDepthBuffer: true }} camera={{ fov: 35, up: [0, 0, d.up], near: d.size / 1e4, far: d.size * 40 }}>
          <View of={d} />
          <ambientLight intensity={1.3} /><directionalLight position={[-1, -2 * d.up, 3 * d.up]} intensity={2.4} />
          {d.world !== undefined && <World radius={d.world} size={d.size} />}
          {d.slope !== undefined && <group rotation={[0, d.slope, d.downhill ?? 0, 'ZYX']}><Grid size={d.size} color={lit('slope') ? 'focus' : 'line'} /></group>}
          {d.orbitPlane && <group rotation={[Math.PI / 2, 0, 0]}><Grid size={d.size * 1.4} /></group>}
          {d.glideHalfAngleDeg !== undefined && <GlideSlope angle={d.glideHalfAngleDeg} size={d.size} top={d.start[2]} lit={lit('glide')} />}
          {d.tiltDeg !== undefined && <Cone at={d.start} angle={d.tiltDeg} long={d.size * 0.16} lit={lit('tilt')} />}
          {d.capture && <Tube {...d.capture} lit={lit('capture')} />}
          {d.corridor && <Corridor of={d.corridor} k={0} lit={lit('corridor')} />}
          {d.velocity && arrow(d.start, d.velocity, 'velocity')}
          {d.arrival && d.target && arrow(d.target, d.arrival, 'arrival')}
          {d.craft.map((c) => <Craft key={c.label} craft={{ ...c, push: undefined }} k={0} />)}
          <Place layer={layer} />
        </Canvas>
      </NoWebGL>
      <ul className="legend">
        {moves && <li title="Which way, not how fast">{key(d.velocity ? 'velocity' : 'arrival')}Velocity</li>}
        {d.glideHalfAngleDeg !== undefined && <li>{mesh('glide')}Glide Slope</li>}
        {d.tiltDeg !== undefined && <li>{mesh('tilt')}Most Tilt</li>}
        {d.corridor && <li>{mesh('corridor')}Approach Corridor</li>}
        {d.capture && <li>{mesh('capture')}Most Sideways Offset</li>}
        {d.orbitPlane && <li><MeshIcon color="text-faint" />Orbit Plane</li>}
      </ul>
    </div>
  )
}
