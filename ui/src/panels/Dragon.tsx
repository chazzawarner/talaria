import { useGLTF } from '@react-three/drei'
import { useMemo } from 'react'
import { type Mesh, Vector3 } from 'three'
import capsule from '../assets/crew_dragon_demo2/dragon.glb?url'
import station from '../assets/crew_dragon_demo2/station.glb?url'
import { token } from '../design/theme'
import type { Model, P, Ringed } from '../scene'
import { Plume } from './Plume'

/** The models have the origin on the docking plane, x out of the port and z away from the Earth. The craft's own z is towards it. */
const OVER: P = [Math.PI, 0, 0]
const modelled = (v: number[]) => new Vector3(v[0], -v[1]!, -v[2]!)
/** How far the ring's face is ahead of its centre, in the simulation. */
const FACE = 0.05
/** Each strut from its joint to the ring's frame, with the ring drawn in. From `assets/vehicles/docking_port.py`. */
const STRUTS: [P, P][] = [
  [[-0.42, 0.263, 0.5393], [-0.05, 0.0713, 0.5806]], [[-0.42, -0.263, 0.5393], [-0.05, -0.0713, 0.5806]],
  [[-0.42, -0.5985, -0.0419], [-0.05, -0.5385, -0.2286]], [[-0.42, -0.3355, -0.4974], [-0.05, -0.4672, -0.3521]],
  [[-0.42, 0.3355, -0.4974], [-0.05, 0.4672, -0.3521]], [[-0.42, 0.5985, -0.0419], [-0.05, 0.5385, -0.2286]],
]
/** Its size is judged from photographs. */
const NOZZLE = 0.1
const AHEAD = new Vector3(1, 0, 0)

export const use = (file: string) => {
  const { scene } = useGLTF(file, false, false)
  return useMemo(() => {
    const model = scene.clone(true)
    model.traverse((o) => { o.castShadow = o.receiveShadow = (o as Mesh).isMesh })
    return model
  }, [scene])
}

export const Dragon = ({ shape, k }: { shape: Model<'crew_dragon'>; k: number }) => <WithRing file={capsule} shape={shape} k={k} nozzle={NOZZLE} />

/** A craft with its soft capture ring where the row says, and the struts following it. */
export function WithRing({ file, shape: s, k, nozzle }: { file: string; shape: Ringed; k: number; nozzle: number }) {
  const model = use(file)
  const { ring, struts } = useMemo(() => ({ ring: model.getObjectByName('ring')!, struts: STRUTS.map((_, i) => model.getObjectByName(`strut_${i}`)!) }), [model])
  const at = s.ring[k]
  if (at) {
    ring.position.copy(modelled([at[0]! + FACE - s.port, at[1]!, at[2]!]))
    const lean = modelled((s.tilt[k] ?? [0, 0, 0]).map((v) => (v * Math.PI) / 180))
    ring.quaternion.setFromAxisAngle(lean.clone().normalize(), lean.length())
  }
  struts.forEach((strut, i) => {
    const [joint, end] = STRUTS[i]!
    const along = new Vector3(...end).applyQuaternion(ring.quaternion).add(ring.position).sub(new Vector3(...joint))
    strut.position.set(...joint)
    strut.quaternion.setFromUnitVectors(AHEAD, along.clone().normalize())
    strut.scale.set(along.length(), 1, 1)
  })
  return <>
    <group position={[s.port, 0, 0]} rotation={OVER}>
      <primitive object={model} />
      {!!s.latched[k] && <group position={ring.position} quaternion={ring.quaternion}><Mark radius={0.74} /></group>}
      {!!s.hooked[k] && <Mark radius={0.84} />}
    </group>
    {s.jets.map((jet, i) => <Plume key={i} at={jet.position_m} way={jet.exhaust} size={nozzle} share={s.firing[k]?.[i] ?? 0} />)}
  </>
}

/** Says that a latch has closed. It is not part of the craft. */
const Mark = ({ radius }: { radius: number }) => <mesh rotation={[0, Math.PI / 2, 0]}><torusGeometry args={[radius, 0.018, 10, 64]} /><meshBasicMaterial color={token('limit')} toneMapped={false} /></mesh>

/** The space station, about its centre of mass. */
export function Station({ shape: { port } }: { shape: Model<'iss'> }) {
  return <group position={port} rotation={OVER}><primitive object={use(station)} /></group>
}
