import { useGLTF } from '@react-three/drei'
import { useThree } from '@react-three/fiber'
import { useContext, useEffect, useMemo } from 'react'
import { AdditiveBlending, BufferAttribute, Color, DoubleSide, LatheGeometry, type Material, type Mesh, MeshBasicMaterial, type MeshStandardMaterial, type Object3D, Quaternion, Vector2, Vector3 } from 'three'
import lander from '../assets/blue_ghost_m1/lander.glb?url'
import { token } from '../design/theme'
import type { Shape } from '../scene'
import { isLit, Parts } from './Lander'

/** Gas spreading into a vacuum: bright at the nozzle, gone by its far end. In units of the nozzle's radius. */
function plume(widest: number, long: number) {
  const n = 14
  const g = new LatheGeometry(Array.from({ length: n + 1 }, (_, i) => new Vector2(0.92 + (widest - 0.92) * (i / n) ** 0.7, -(i / n) * long)), 28)
  const at = g.attributes.position!
  g.setAttribute('color', new BufferAttribute(new Float32Array(Array.from({ length: at.count }, (_, i) => (1 + at.getY(i) / long) ** 2.2).flatMap((v) => [v, v, v])), 3))
  return g.rotateX(Math.PI / 2) // Lathes are made about y; the engines point along -z.
}
const [CORE, SPREAD] = [plume(1.25, 6), plume(5, 15)]
const NOZZLE = { rcs: 0.094, main: 0.22 }
const FOUR = [0, 1, 2, 3]
/** Which part of the scenario's lander a piece of the model is. */
function partOf(o: Object3D | null): string {
  for (; o; o = o.parent) if (/^(leg|piston|pad)_\d$/.test(o.name)) return 'legs'
  return 'visual'
}

/** The model, with every moving part where the row says. Its own origin is on the ground between the pads. */
export function BlueGhost({ shape: s, k }: { shape: Extract<Shape, { kind: 'model' }>; k: number }) {
  const { scene } = useGLTF(lander, false, false)
  const canvas = useThree((t) => t.gl.domElement)
  const { lit, pick } = useContext(Parts)
  const invalidate = useThree((t) => t.invalidate)
  const { model, legs, nozzles, core, spread } = useMemo(() => {
    const model = scene.clone(true)
    model.traverse((o) => { o.castShadow = o.receiveShadow = (o as Mesh).isMesh })
    const part = (name: string) => model.getObjectByName(name)!
    // The colour of forces in this app, paled towards the white of hot gas.
    const tint = (white: number) => new Color(token('force', canvas)).lerp(new Color(1, 1, 1), white)
    const gas = (color: Color, opacity: number) => new MeshBasicMaterial({ color, opacity, vertexColors: true, transparent: true, blending: AdditiveBlending, depthWrite: false, side: DoubleSide })
    return {
      model, core: gas(tint(0.85), 0.42), spread: gas(tint(0.35), 0.2),
      legs: FOUR.map((i) => ({ piston: part(`piston_${i}`), pad: part(`pad_${i}`), level: part(`pad_${i}`).quaternion.clone() })),
      nozzles: [...(s.rcs[0] ?? []).map((_, i) => ({ id: `rcs/${i}`, at: part(`rcs_${i}`).position, size: NOZZLE.rcs })), { id: 'main', at: part('main_engine').position, size: NOZZLE.main }],
    }
  }, [scene, canvas, s])

  legs.forEach(({ piston, pad, level }, i) => {
    piston.position.setZ(s.stroke[k]?.[i] ?? 0)
    const [x = 0, y = 0] = (s.padTilt[k] ?? []).slice(2 * i, 2 * i + 2).map((v) => (v * Math.PI) / 180)
    const angle = Math.hypot(x, y)
    // Recorded about the body's axes, and the pad hangs from a leg that leans.
    pad.quaternion.copy(level)
    if (angle) pad.quaternion.multiply(new Quaternion().setFromAxisAngle(new Vector3(x / angle, y / angle, 0), angle))
  })
  useEffect(() => {
    const own: [Mesh, Mesh['material']][] = []
    model.traverse((o) => {
      const mesh = o as Mesh
      if (!mesh.isMesh || !isLit(lit, partOf(o))) return
      own.push([mesh, mesh.material])
      const glow = (m: Material) => Object.assign(m.clone(), { emissive: new Color(token('focus', canvas)), emissiveIntensity: 0.55, emissiveMap: null } satisfies Partial<MeshStandardMaterial>)
      mesh.material = Array.isArray(mesh.material) ? mesh.material.map(glow) : glow(mesh.material)
    })
    invalidate()
    return () => own.forEach(([mesh, before]) => { [mesh.material].flat().forEach((m) => m.dispose()); mesh.material = before })
  }, [model, lit, canvas, invalidate])
  return <group position={[0, 0, -s.soles]}>
    <primitive object={model} onClick={pick && ((e: { delta: number; object: Object3D; stopPropagation: () => void }) => { if (e.delta < 4) { e.stopPropagation(); pick(partOf(e.object)) } })} />
    {/* The nozzles are part of the body's mesh, so a ring marks a chosen one and a ball round each is pressed. */}
    {pick && nozzles.map(({ id, at, size }) => <group key={id} position={at}>
      <mesh onClick={(e) => { if (e.delta < 4) { e.stopPropagation(); pick(id) } }}><sphereGeometry args={[size * 1.2, 12, 8]} /><meshBasicMaterial transparent opacity={0} depthWrite={false} /></mesh>
      {isLit(lit, id) && <mesh renderOrder={12}><torusGeometry args={[size * 1.7, size * 0.24, 10, 32]} /><meshBasicMaterial color={token('focus', canvas)} transparent depthTest={false} /></mesh>}
    </group>)}
    {nozzles.map(({ at, size }, i) => {
      const share = (i < nozzles.length - 1 ? s.rcs[k]?.[i] : s.main[k]) ?? 0
      return share > 0 && <group key={i} position={at} scale={[size, size, size * Math.max(0.2, share)]}><mesh geometry={CORE} material={core} /><mesh geometry={SPREAD} material={spread} /></group>
    })}
  </group>
}
