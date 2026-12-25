import { useMemo } from 'react'
import { type Object3D, Quaternion, Vector3 } from 'three'
import file from '../assets/perseverance/perseverance.glb?url'
import { fromDown, type Model, type P } from '../scene'
import { use } from './Dragon'
import { Plume } from './Plume'

/** The mouth of an engine, in metres. */
const NOZZLE = 0.155
const AHEAD = new Vector3(1, 0, 0)

/** A part by itself, about its own origin: in the file they stand as they fly joined. */
const alone = (model: Object3D, name: string) => { const part = model.getObjectByName(name)!.clone(true); part.position.set(0, 0, 0); return part }

/** Mars 2020's descent stage, its engines, and the bridles while they still hold the rover. */
export function SkyCrane({ shape: { jets, most, thrust, bridles }, k }: { shape: Model<'sky_crane'>; k: number }) {
  const model = use(file)
  const { stage, ropes } = useMemo(() => ({ stage: alone(model, 'stage'), ropes: [0, 1, 2].map(() => alone(model, 'bridle')) }), [model])
  const ends = bridles(k)
  ropes.forEach((rope, i) => {
    const end = new Vector3(...(ends[i] ?? [0, 0, 0]))
    rope.visible = !!ends[i]
    // One metre along x, so it is stretched along that alone.
    rope.scale.set(end.length() || 1, 1, 1)
    rope.quaternion.copy(new Quaternion().setFromUnitVectors(AHEAD, end.normalize()))
  })
  return <>
    <primitive object={stage} />
    {ropes.map((rope, i) => <primitive key={i} object={rope} />)}
    {jets.map((jet, i) => <Plume key={i} at={jet.position_m as P} way={jet.exhaust} size={NOZZLE} share={(thrust[k]?.[i] ?? 0) / most} />)}
  </>
}

/** The rover, its legs where the row says. The model is built with them down. */
export function Perseverance({ shape: { legs, folded }, k }: { shape: Model<'perseverance'>; k: number }) {
  const model = use(file)
  const body = useMemo(() => alone(model, 'body'), [model])
  for (const { name, turn } of fromDown(legs[k], folded)) body.getObjectByName(name)!.rotation.set(0, turn, 0)
  return <primitive object={body} />
}
