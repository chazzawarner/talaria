import { useThree } from '@react-three/fiber'
import { useMemo } from 'react'
import { AdditiveBlending, BufferAttribute, Color, DoubleSide, LatheGeometry, MeshBasicMaterial, Quaternion, Vector2, Vector3 } from 'three'
import { token } from '../design/theme'
import type { P } from '../scene'

/** Gas spreading into a vacuum: bright at the nozzle, gone by its far end. In units of the nozzle's radius. */
function plume(widest: number, long: number) {
  const n = 14
  const g = new LatheGeometry(Array.from({ length: n + 1 }, (_, i) => new Vector2(0.92 + (widest - 0.92) * (i / n) ** 0.7, -(i / n) * long)), 28)
  const at = g.attributes.position!
  g.setAttribute('color', new BufferAttribute(new Float32Array(Array.from({ length: at.count }, (_, i) => (1 + at.getY(i) / long) ** 2.2).flatMap((v) => [v, v, v])), 3))
  return g.rotateX(Math.PI / 2) // Lathes are made about y; the engines point along -z.
}
const [CORE, SPREAD] = [plume(1.25, 6), plume(5, 15)]
const DOWN = new Vector3(0, 0, -1)

/** One engine's exhaust, for the share of the time it fired. It leaves along `way`, or -z. */
export function Plume({ at, way, size, share }: { at: P; way?: P; size: number; share: number }) {
  const canvas = useThree((t) => t.gl.domElement)
  const { core, spread } = useMemo(() => {
    // The colour of forces in this app, paled towards the white of hot gas.
    const tint = (white: number) => new Color(token('force', canvas)).lerp(new Color(1, 1, 1), white)
    const gas = (color: Color, opacity: number) => new MeshBasicMaterial({ color, opacity, vertexColors: true, transparent: true, blending: AdditiveBlending, depthWrite: false, side: DoubleSide })
    return { core: gas(tint(0.85), 0.42), spread: gas(tint(0.35), 0.2) }
  }, [canvas])
  const turn = useMemo(() => (way ? new Quaternion().setFromUnitVectors(DOWN, new Vector3(...way).normalize()) : new Quaternion()), [way])
  if (share <= 0) return null
  return <group position={at} quaternion={turn} scale={[size, size, size * Math.max(0.2, share)]}><mesh geometry={CORE} material={core} /><mesh geometry={SPREAD} material={spread} /></group>
}
