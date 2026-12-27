import { useMemo } from 'react'
import { Object3D } from 'three'
import target from '../assets/clearspace_1/proba_1.glb?url'
import servicer from '../assets/clearspace_1/servicer.glb?url'
import type { Model } from '../scene'
import { use } from './Dragon'
import { Plume } from './Plume'

/** Larger than life, or it could not be seen. */
const NOZZLE = 0.06
const radians = (deg: number) => (deg * Math.PI) / 180

/** The servicer, each link of its arms turned by its own joint. */
export function ClearSpace({ shape: { jets, firing, arms, bends }, k }: { shape: Model<'clearspace_1'>; k: number }) {
  const model = use(servicer)
  const { body, joints } = useMemo(() => {
    const joints: Object3D[] = []
    const body = model.getObjectByName('body')!.clone(true)
    for (const arm of arms) {
      const root = new Object3D()
      root.rotation.x = radians(arm.around)
      body.add(root)
      let from: Object3D = root
      let at: [number, number, number] = [arm.forward, arm.outward, 0]
      arm.links.forEach((long, i) => {
        // The model holds one arm of each kind.
        const link = model.getObjectByName(`${arm.name}_${i}`)!.clone(true)
        link.position.set(...at)
        from.add(link)
        joints.push(link)
        from = link
        at = [long, 0, 0]
      })
    }
    return { body, joints }
  }, [model, arms])
  joints.forEach((joint, i) => joint.rotation.set(0, 0, radians(bends[k]?.[i] ?? 0)))
  return <>
    <primitive object={body} />
    {jets.map((jet, i) => <Plume key={i} at={jet.position_m} way={jet.exhaust} size={NOZZLE} share={firing[k]?.[i] ?? 0} />)}
  </>
}

/** Its model is about the middle of its box. */
export const Proba = ({ shape: { middle } }: { shape: Model<'proba_1'> }) => <group position={middle}><primitive object={use(target)} /></group>
