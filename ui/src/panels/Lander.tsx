import { useMemo } from 'react'
import { DoubleSide, FrontSide, Quaternion, Vector3 } from 'three'
import { token } from '../design/theme'
import type { P, Push } from '../scene'

export const upright: P = [Math.PI / 2, 0, 0] // Cylinders are made along y.
export const Solid = ({ color, open }: { color: string; open?: boolean }) => <meshStandardMaterial color={token(color)} roughness={0.75} metalness={0.1} flatShading transparent side={open ? DoubleSide : FrontSide} />

/** A stand-in at the given size, with its feet at the origin and its nozzle downwards. */
export function Lander({ radius, height, push }: { radius: number; height: number; push?: Push }) {
  const w = radius / height // Everything below is in units of the body's height.
  return (
    <group scale={height}>
      <mesh rotation={upright} position={[0, 0, 0.62]}><cylinderGeometry args={[w * 0.92, w, 0.42, 8]} /><Solid color="craft" /></mesh>
      <mesh rotation={upright} position={[0, 0, 0.915]}><cylinderGeometry args={[w * 0.38, w * 0.66, 0.17, 8]} /><Solid color="craft" /></mesh>
      <mesh rotation={upright} position={[0, 0, 0.31]}><cylinderGeometry args={[w * 0.16, w * 0.36, 0.22, 16, 1, true]} /><Solid color="craft-dark" open /></mesh>
      {[0, 1, 2, 3].map((i) => (
        <group key={i} rotation={[0, 0, Math.PI / 4 + (i * Math.PI) / 2]}>
          <Strut from={[w * 0.9, 0, 0.7]} to={[w * 1.6, 0, 0.03]} width={0.035} />
          <Strut from={[w * 0.75, 0, 0.43]} to={[w * 1.42, 0, 0.2]} width={0.022} />
          <mesh rotation={upright} position={[w * 1.6, 0, 0.02]}><cylinderGeometry args={[0.13, 0.15, 0.04, 14]} /><Solid color="craft" /></mesh>
        </group>
      ))}
      {push && <Arrow from={[0, 0, 0.2]} push={push} long={1.2} thick={0.035} />}
    </group>
  )
}

/** One arrow, the way the exhaust goes. Its length is the recorded share of the most there can be. */
export function Arrow({ from, push, long, thick }: { from: P; push: Push; long: number; thick: number }) {
  const turn = useMemo(() => new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), new Vector3(...push.dir)), [push])
  const length = long * push.share
  return (
    <group position={from} quaternion={turn}>
      <mesh position={[0, length / 2, 0]}><cylinderGeometry args={[thick, thick, length, 8]} /><meshBasicMaterial color={token('force')} transparent /></mesh>
      <mesh position={[0, length + thick * 3.4, 0]}><coneGeometry args={[thick * 3.1, thick * 7.4, 14]} /><meshBasicMaterial color={token('force')} transparent /></mesh>
    </group>
  )
}

export function Strut({ from, to, width }: { from: P; to: P; width: number }) {
  const { middle, turn, length } = useMemo(() => {
    const [a, b] = [new Vector3(...from), new Vector3(...to)]
    const along = b.clone().sub(a)
    return { middle: a.add(b).multiplyScalar(0.5), length: along.length(), turn: new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), along.normalize()) }
  }, [from.join(), to.join()])
  return <mesh position={middle} quaternion={turn}><cylinderGeometry args={[width, width, length, 6]} /><Solid color="craft-dark" /></mesh>
}
