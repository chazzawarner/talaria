import { useMemo, useRef } from 'react'
import { BackSide, Color, type DirectionalLight, Object3D, ShaderMaterial, Vector3 } from 'three'
import type { P } from '../scene'

/** The same numbers every time, so what is drawn by chance never moves. */
export function chance(seed: number) {
  return () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 2 ** 32 }
}

/** The shadow box follows the craft, so a few metres of it get every pixel. */
export function Sun({ from: way, on, shaded, reach, strength = 5.5, away = 30 }: { from: Vector3; on: P; shaded: boolean; reach: number; strength?: number; /** How far off it stands, in metres: past the craft's far end. */ away?: number }) {
  const light = useRef<DirectionalLight>(null)
  const aim = useMemo(() => new Object3D(), [])
  aim.position.set(...on)
  aim.updateMatrixWorld()
  const from = new Vector3(...on).addScaledVector(way, away)
  return <>
    <primitive object={aim} />
    <directionalLight ref={light} position={from} target={aim} intensity={strength} color={new Color(1, 0.985, 0.96)} castShadow={shaded} shadow-mapSize={[4096, 4096]} shadow-radius={2} shadow-bias={-0.0004} shadow-normalBias={0.012}>
      <orthographicCamera attach="shadow-camera" args={[-reach, reach, reach, -reach, 1, 700]} />
    </directionalLight>
  </>
}

export function Stars() {
  const at = useMemo(() => {
    const next = chance(5)
    return new Float32Array(Array.from({ length: 1600 }, () => {
      const [z, a] = [2 * next() - 1, 2 * Math.PI * next()]
      const flat = Math.sqrt(1 - z * z)
      return new Vector3(flat * Math.cos(a), flat * Math.sin(a), z).multiplyScalar(6e6).toArray()
    }).flat())
  }, [])
  return <points frustumCulled={false}><bufferGeometry><bufferAttribute attach="attributes-position" args={[at, 3]} /></bufferGeometry><pointsMaterial color={new Color(0.32, 0.33, 0.36)} size={1.4} sizeAttenuation={false} /></points>
}

/** A clear sky, paler towards the horizon and round the sun. */
export const clear = (low: Color, high: Color, sun: Vector3, glow = new Color(0.25, 0.225, 0.1875)) => new ShaderMaterial({
  side: BackSide, depthWrite: false, uniforms: { low: { value: low }, high: { value: high }, sun: { value: sun }, glow: { value: glow } },
  vertexShader: `#include <common>
    #include <logdepthbuf_pars_vertex>
    varying vec3 vWay; void main() { vWay = position; vec4 mvPosition = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mvPosition;
    #include <logdepthbuf_vertex>
    }`,
  fragmentShader: `#include <common>
    #include <logdepthbuf_pars_fragment>
    uniform vec3 low, high, sun, glow; varying vec3 vWay;
    void main() {
    #include <logdepthbuf_fragment>
      vec3 way = normalize(vWay); float up = max(way.z, 0.0);
      vec3 sky = mix(low, high, 1.0 - exp(-4.0 * up)) + glow * pow(max(dot(way, sun), 0.0), 24.0);
      gl_FragColor = vec4(sky, 1.0);
    #include <colorspace_fragment>
    }`,
})
