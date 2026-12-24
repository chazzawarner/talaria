import { useGLTF } from '@react-three/drei'
import { useMemo } from 'react'
import { type Mesh, Quaternion, Vector3 } from 'three'
import lander from '../assets/blue_ghost_m1/lander.glb?url'
import type { Model } from '../scene'
import { Plume } from './Plume'

const NOZZLE = { rcs: 0.094, main: 0.22 }
const FOUR = [0, 1, 2, 3]

/** The model, with every moving part where the row says. Its own origin is on the ground between the pads. */
export function BlueGhost({ shape: s, k }: { shape: Model<'blue_ghost'>; k: number }) {
  const { scene } = useGLTF(lander, false, false)
  const { model, legs, nozzles } = useMemo(() => {
    const model = scene.clone(true)
    model.traverse((o) => { o.castShadow = o.receiveShadow = (o as Mesh).isMesh })
    const part = (name: string) => model.getObjectByName(name)!
    return {
      model,
      legs: FOUR.map((i) => ({ piston: part(`piston_${i}`), pad: part(`pad_${i}`), level: part(`pad_${i}`).quaternion.clone() })),
      nozzles: [...(s.rcs[0] ?? []).map((_, i) => ({ at: part(`rcs_${i}`).position, size: NOZZLE.rcs })), { at: part('main_engine').position, size: NOZZLE.main }],
    }
  }, [scene, s])

  legs.forEach(({ piston, pad, level }, i) => {
    piston.position.setZ(s.stroke[k]?.[i] ?? 0)
    const [x = 0, y = 0] = (s.padTilt[k] ?? []).slice(2 * i, 2 * i + 2).map((v) => (v * Math.PI) / 180)
    const angle = Math.hypot(x, y)
    // Recorded about the body's axes, and the pad hangs from a leg that leans.
    pad.quaternion.copy(level)
    if (angle) pad.quaternion.multiply(new Quaternion().setFromAxisAngle(new Vector3(x / angle, y / angle, 0), angle))
  })
  return <group position={[0, 0, -s.soles]}>
    <primitive object={model} />
    {nozzles.map(({ at, size }, i) => <Plume key={i} at={at.toArray()} size={size} share={(i < nozzles.length - 1 ? s.rcs[k]?.[i] : s.main[k]) ?? 0} />)}
  </group>
}
