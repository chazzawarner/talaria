import { useMemo } from 'react'
import { Quaternion } from 'three'
import orion from '../assets/artemis_iii/orion.glb?url'
import port from '../assets/artemis_iii/port.glb?url'
import ship from '../assets/starship_flight15/starship.glb?url'
import type { Model } from '../scene'
import { use, WithRing } from './Dragon'
import { Plume } from './Plume'

/** The docking plane over the skirt, from `assets/vehicles/starship_port/build.py`. */
const PLANE = 52.6
/** Larger than life, to be seen from far enough off to see the ship. */
const [ORION, SHIP] = [0.17, 0.6]

export const Orion = ({ shape, k }: { shape: Model<'orion'>; k: number }) => <WithRing file={orion} shape={shape} k={k} nozzle={ORION} />

/** The Starship that lands, with a port on its nose. The model has its nose along z and its belly towards x; this craft has them the other way round. */
export function StarshipWithPort({ shape: { port: at, jets, firing }, k }: { shape: Model<'starship_with_port'>; k: number }) {
  const turn = useMemo(() => new Quaternion(Math.SQRT1_2, 0, Math.SQRT1_2, 0), [])
  return <>
    <group position={[at[0] - PLANE, at[1], at[2]]} quaternion={turn}><primitive object={use(ship)} /><primitive object={use(port)} /></group>
    {jets.map((jet, i) => <Plume key={i} at={jet.position_m} way={jet.exhaust} size={SHIP} share={firing[k]?.[i] ?? 0} />)}
  </>
}
