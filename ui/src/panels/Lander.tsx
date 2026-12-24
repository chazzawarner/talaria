import { useThree } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import { DoubleSide, FrontSide, Quaternion, Vector3 } from 'three'
import { token } from '../design/theme'

type P = [number, number, number]
const UP = new Vector3(0, 0, 1)
/** Height of the nozzle's mouth. */
const NOZZLE = 0.2
/** A stand-in at the vehicle's recorded size, to scale, with its feet at the recorded position. A run records no
 *  attitude, so it points along its recorded thrust. One arrow leaves the nozzle
 *  the way the exhaust does, opposite to the force; its length is the recorded throttle. */
export function Lander({ at, up, throttle, radius, height, touching }: {
  at: P; up: P; throttle: number; radius: number; height: number; touching: boolean
}) {
  const invalidate = useThree((s) => s.invalidate)
  const turn = useMemo(() => new Quaternion().setFromUnitVectors(UP, new Vector3(...up).normalize()), [up])
  useEffect(() => invalidate(), [at, turn, throttle, touching, invalidate])
  const w = radius / height // Everything below is in units of the body's height.
  const [body, dark, force] = ['craft', 'craft-dark', 'force'].map(token)
  const solid = (color: string, open = false) => <meshStandardMaterial color={color} roughness={0.75} metalness={0.1} flatShading transparent side={open ? DoubleSide : FrontSide} />
  const glow = <meshBasicMaterial color={force} transparent />
  const upright: P = [Math.PI / 2, 0, 0] // Cylinders are made along y.
  const arrow = 1.2 * throttle
  return <>
    <mesh scale={height} position={[at[0], at[1], 0]} renderOrder={5}>
      {touching ? <ringGeometry args={[w * 1.75, w * 1.95, 40]} /> : <circleGeometry args={[w * 1.2, 32]} />}
      <meshBasicMaterial color={token('text-dim')} transparent opacity={touching ? 0.75 : 0.28} depthTest={false} side={DoubleSide} />
    </mesh>
    <group scale={height} position={at} quaternion={turn} renderOrder={10}>
      <mesh rotation={upright} position={[0, 0, 0.62]}><cylinderGeometry args={[w * 0.92, w, 0.42, 8]} />{solid(body!)}</mesh>
      <mesh rotation={upright} position={[0, 0, 0.915]}><cylinderGeometry args={[w * 0.38, w * 0.66, 0.17, 8]} />{solid(body!)}</mesh>
      <mesh rotation={upright} position={[0, 0, 0.31]}><cylinderGeometry args={[w * 0.16, w * 0.36, 0.22, 16, 1, true]} />{solid(dark!, true)}</mesh>
      {[0, 1, 2, 3].map((i) => (
        <group key={i} rotation={[0, 0, Math.PI / 4 + (i * Math.PI) / 2]}>
          <Strut from={[w * 0.9, 0, 0.7]} to={[w * 1.6, 0, 0.03]} width={0.035} color={dark!} />
          <Strut from={[w * 0.75, 0, 0.43]} to={[w * 1.42, 0, 0.2]} width={0.022} color={dark!} />
          <mesh rotation={upright} position={[w * 1.6, 0, 0.02]}><cylinderGeometry args={[0.13, 0.15, 0.04, 14]} />{solid(body!)}</mesh>
        </group>
      ))}
      {throttle > 0 && <>
        <mesh rotation={upright} position={[0, 0, NOZZLE - arrow / 2]}><cylinderGeometry args={[0.035, 0.035, arrow, 8]} />{glow}</mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, NOZZLE - arrow - 0.12]}><coneGeometry args={[0.11, 0.26, 14]} />{glow}</mesh>
      </>}
    </group>
  </>
}

function Strut({ from, to, width, color }: { from: P; to: P; width: number; color: string }) {
  const { middle, turn, length } = useMemo(() => {
    const [a, b] = [new Vector3(...from), new Vector3(...to)]
    const along = b.clone().sub(a)
    return { middle: a.add(b).multiplyScalar(0.5), length: along.length(), turn: new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), along.normalize()) }
  }, [from.join(), to.join()])
  return <mesh position={middle} quaternion={turn}><cylinderGeometry args={[width, width, length, 6]} /><meshStandardMaterial color={color} roughness={0.75} transparent /></mesh>
}
