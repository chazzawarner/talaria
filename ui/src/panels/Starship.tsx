import { useGLTF } from '@react-three/drei'
import { useMemo } from 'react'
import type { Mesh } from 'three'
import ship from '../assets/starship_flight15/starship.glb?url'
import { folded, type Model, swivelled } from '../scene'
import { Flame } from './Flame'

/** From an engine's pivot to the end of its nozzle, and the nozzle's radius there. Judged from photographs, as the model is. */
const [NOZZLE, WIDE] = [2.9, 0.65]

/** Starship about its centre of mass, its flaps and engines where the row says. The model's origin is at the bottom of its skirt. */
export function Starship({ shape: s, k }: { shape: Model<'starship'>; k: number }) {
  const { scene } = useGLTF(ship, false, false)
  const { model, flaps, engines } = useMemo(() => {
    const model = scene.clone(true)
    model.traverse((o) => { o.castShadow = o.receiveShadow = (o as Mesh).isMesh })
    const part = (name: string) => model.getObjectByName(name)!
    return { model, flaps: s.hinges.map((_, i) => part(`flap_${i}`)), engines: s.pivots.map((_, i) => part(`raptor_${i}`)) }
  }, [scene, s])

  flaps.forEach((flap, i) => flap.quaternion.copy(folded(s.hinges[i]!, s.folds[k]?.[i])))
  engines.forEach((engine, i) => {
    engine.position.set(...s.pivots[i]!)
    engine.quaternion.copy(swivelled(s.swivel[k], i))
  })
  return <group position={[0, 0, -s.low]}>
    <primitive object={model} />
    {engines.map((engine, i) => <group key={i} position={engine.position} quaternion={engine.quaternion}><Flame at={[0, 0, -NOZZLE]} size={WIDE} share={s.throttle[k]?.[i] ?? 0} k={k + 37 * i} /></group>)}
  </group>
}
