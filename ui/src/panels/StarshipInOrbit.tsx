import { Line, useGLTF } from '@react-three/drei'
import { useThree } from '@react-three/fiber'
import { useMemo } from 'react'
import { type Mesh, Vector3 } from 'three'
import ship from '../assets/starship_flight15/starship.glb?url'
import gear from '../assets/starship_refuelling/docking.glb?url'
import { token } from '../design/theme'
import type { Model, P, Tank } from '../scene'
import { Plume } from './Plume'

/** Larger than life, to be seen from far enough off to see the ship. */
const NOZZLE = 0.6
/** Between the plates of two docked ships, from `assets/vehicles/starship_docking/build.py`, and where the four probes meet the other ship. */
const REACH = 0.36
const TIPS: P[] = [[-6.15, 2.89, 34.5], [-6.15, -2.89, 34.5], [-5.37, 1.83, 2.55], [-5.37, -1.83, 2.55]]
/** The two lines, either side of the middle of the plate. */
const ASIDE = 0.2

const use = (file: string) => {
  const { scene } = useGLTF(file, false, false)
  return useMemo(() => {
    const model = scene.clone(true)
    model.traverse((o) => { o.castShadow = o.receiveShadow = (o as Mesh).isMesh })
    return model
  }, [scene])
}

/** The Starship that lands, with its flaps out. The model has its belly towards +x, and this craft its back. */
export function StarshipInOrbit({ shape: s, k }: { shape: Model<'starship_in_orbit'>; k: number }) {
  return <>
    <group position={[0, 0, -s.low]}>
      <group rotation={[0, 0, Math.PI]}>
        <primitive object={use(ship)} />
        {s.gear && <Gear shape={s} gear={s.gear} k={k} />}
      </group>
      {s.tanks.map((tank, i) => <Inside key={i} tank={tank} kg={s.kg[k]?.[i] ?? 0} middle={s.middle[k]?.[i] ?? tank.bottom} color={`axis-${i + 1}`}
        line={(s.flow[k]?.[i] ?? 0) > 0 ? [[0, 0, tank.bottom], [s.port - 1, 0, s.connection], [s.port, (i ? 1 : -1) * (s.gear ? 1 : -1) * ASIDE, s.connection]] : undefined} />)}
    </group>
    {s.jets.map((jet, i) => <Plume key={i} at={jet.position_m} way={jet.exhaust} size={NOZZLE} share={s.firing[k]?.[i] ?? 0} />)}
  </>
}

/** The probes where the row says, and the propellant lines, which reach across once the ships are locked. */
function Gear({ shape: s, gear: g, k }: { shape: Model<'starship_in_orbit'>; gear: NonNullable<Model<'starship_in_orbit'>['gear']>; k: number }) {
  const model = use(gear)
  const { probes, lines } = useMemo(() => {
    const lines = [0, 1].map((i) => model.getObjectByName(`coupling_${i}`)!)
    return { probes: model.getObjectByName('probes')!, lines: lines.map((line) => ({ line, out: line.position.x })) }
  }, [model])
  const at = g.probes[k]
  if (at) {
    probes.position.set(-at[0]!, -at[1]!, at[2]! + s.low)
    const [x, y, z] = (g.tilt[k] ?? [0, 0, 0]).map((v) => (v * Math.PI) / 180) as P
    const lean = new Vector3(-x, -y, z)
    probes.quaternion.setFromAxisAngle(lean.clone().normalize(), lean.length())
  }
  lines.forEach(({ line, out }) => { line.position.x = out + (g.locked[k] ? 0 : REACH) })
  return <>
    <primitive object={model} />
    {!!g.latched[k] && TIPS.map((tip, i) => <Mark key={i} at={tip} radius={0.62} />)}
    {!!g.locked[k] && <Mark at={[-s.port, 0, s.connection]} radius={0.5} />}
  </>
}

/** Says that a latch has closed. It is not part of the craft. */
const Mark = ({ at, radius }: { at: P; radius: number }) => {
  const canvas = useThree((c) => c.gl.domElement)
  return <mesh position={at} rotation={[0, Math.PI / 2, 0]}><torusGeometry args={[radius, 0.05, 10, 48]} /><meshBasicMaterial color={token('limit', canvas)} toneMapped={false} /></mesh>
}

/** One tank seen through the hull: its outline, its liquid as deep as it is, and the way the liquid takes while it flows. */
function Inside({ tank: t, kg, middle, color, line }: { tank: Tank; kg: number; middle: number; color: string; line?: P[] }) {
  const canvas = useThree((c) => c.gl.domElement)
  const ink = token(color, canvas)
  const outline = useMemo(() => {
    const ring = (z: number) => Array.from({ length: 64 }, (_, i) => [i, i + 1]).flat().map((i): P => [t.radius * Math.cos((i * Math.PI) / 32), t.radius * Math.sin((i * Math.PI) / 32), z])
    return [...ring(t.bottom), ...ring(t.top)]
  }, [t])
  const deep = kg / t.kgPerM
  return <>
    <Line points={outline} segments color={ink} lineWidth={1} transparent opacity={0.45} depthTest={false} depthWrite={false} renderOrder={20} />
    <mesh position={[0, 0, middle]} rotation={[Math.PI / 2, 0, 0]} renderOrder={21}>
      <cylinderGeometry args={[t.radius * 0.98, t.radius * 0.98, deep, 48]} />
      <meshBasicMaterial color={ink} transparent opacity={0.62} depthTest={false} depthWrite={false} toneMapped={false} />
    </mesh>
    {line && <Line points={line} color={ink} lineWidth={4} transparent depthTest={false} depthWrite={false} renderOrder={22} />}
  </>
}
