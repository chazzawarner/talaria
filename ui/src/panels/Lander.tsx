import { createContext, useContext, useMemo, type ReactNode } from 'react'
import { DoubleSide, FrontSide, Quaternion, Vector3 } from 'three'
import { token } from '../design/theme'
import { type P, type Push, STAND_IN as NOZZLE } from '../scene'

export const upright: P = [Math.PI / 2, 0, 0] // Cylinders are made along y.

/** Where the parts of a craft can be chosen: which one is, and what to do when another is pressed. A part
 *  is named by its place in the scenario, such as `rcs/3`. The whole craft is ''. */
export const Parts = createContext<{ lit?: string; pick?: (id: string) => void }>({})
const Lit = createContext(false)
export const isLit = (lit: string | undefined, id: string) => lit !== undefined && (lit === '' || id === lit || id.startsWith(`${lit}/`))
export function Part({ id, children }: { id: string; children: ReactNode }) {
  const { lit, pick } = useContext(Parts)
  // A press that turned the camera is not a choice.
  return <Lit.Provider value={isLit(lit, id)}><group onClick={pick && ((e) => { if (e.delta < 4) { e.stopPropagation(); pick(id) } })}>{children}</group></Lit.Provider>
}
export const Solid = ({ color, open }: { color: string; open?: boolean }) => <meshStandardMaterial color={token(useContext(Lit) ? 'focus' : color)} roughness={0.75} metalness={0.1} flatShading transparent side={open ? DoubleSide : FrontSide} />

/** Turns something that points down to point along the exhaust. */
const along = (dir: P) => new Quaternion().setFromUnitVectors(new Vector3(0, 0, -1), new Vector3(...dir))

/** A stand-in at the given size, with its feet at the origin and its nozzle along the exhaust. */
export function Lander({ radius, height, push }: { radius: number; height: number; push?: Push }) {
  const w = radius / height // Everything below is in units of the body's height.
  return (
    <group scale={height}>
      <Part id="visual">
      <mesh rotation={upright} position={[0, 0, 0.62]}><cylinderGeometry args={[w * 0.92, w, 0.42, 8]} /><Solid color="craft" /></mesh>
      <mesh rotation={upright} position={[0, 0, 0.915]}><cylinderGeometry args={[w * 0.38, w * 0.66, 0.17, 8]} /><Solid color="craft" /></mesh>
      {[0, 1, 2, 3].map((i) => (
        <group key={i} rotation={[0, 0, Math.PI / 4 + (i * Math.PI) / 2]}>
          <Strut from={[w * 0.9, 0, 0.7]} to={[w * 1.6, 0, 0.03]} width={0.035} />
          <Strut from={[w * 0.75, 0, 0.43]} to={[w * 1.42, 0, 0.2]} width={0.022} />
          <mesh rotation={upright} position={[w * 1.6, 0, 0.02]}><cylinderGeometry args={[0.13, 0.15, 0.04, 14]} /><Solid color="craft" /></mesh>
        </group>
      ))}
      </Part>
      <Part id="engine"><group position={[0, 0, NOZZLE.top]} quaternion={push ? along(push.dir) : undefined}>
        <mesh rotation={upright} position={[0, 0, -0.11]}><cylinderGeometry args={[w * 0.16, w * 0.36, 0.22, 16, 1, true]} /><Solid color="craft-dark" open /></mesh>
        {push && <Arrow from={[0, 0, NOZZLE.end - NOZZLE.top]} push={DOWN(push.share)} long={1.2} thick={0.035} />}
      </group></Part>
    </group>
  )
}

const DOWN = (share: number): Push => ({ dir: [0, 0, -1], share })
/** One arrow, the way the exhaust goes. Its length is the recorded share of the most there can be. */
export function Arrow({ from, push, long, thick, color = 'force', over }: { from: P; push: Push; long: number; thick: number; color?: string; over?: boolean }) {
  const turn = useMemo(() => new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), new Vector3(...push.dir)), [push])
  const length = long * push.share
  return (
    <group position={from} quaternion={turn}>
      <mesh position={[0, length / 2, 0]} renderOrder={over ? 20 : 0}><cylinderGeometry args={[thick, thick, length, 8]} /><meshBasicMaterial color={token(color)} transparent depthTest={!over} /></mesh>
      <mesh position={[0, length + thick * 3.4, 0]} renderOrder={over ? 20 : 0}><coneGeometry args={[thick * 3.1, thick * 7.4, 14]} /><meshBasicMaterial color={token(color)} transparent depthTest={!over} /></mesh>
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
