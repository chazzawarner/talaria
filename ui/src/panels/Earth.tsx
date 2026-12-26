import { Environment } from '@react-three/drei'
import { useLoader } from '@react-three/fiber'
import { useMemo } from 'react'
import { AdditiveBlending, BackSide, Color, Matrix4, MeshBasicMaterial, Quaternion, ShaderMaterial, SRGBColorSpace, TextureLoader, Vector3 } from 'three'
import image from '../assets/earth.webp'
import type { P } from '../scene'
import { Stars, Sun } from './Sky'

/** Chosen to show the craft: high and to one side. At the real docking the sun was low. */
const SUN = new Vector3(0.5, -0.62, -0.6).normalize()
const deg = Math.PI / 180
/** NASA said the docking was over the northern border of China and Mongolia. Heading north there is a guess. */
const [TILT, PLACE] = [51.6 * deg, { lat: 47 * deg, lon: 115 * deg }]
const ALONG = Math.asin(Math.sin(PLACE.lat) / Math.sin(TILT))
const NODE = PLACE.lon - Math.atan2(Math.cos(TILT) * Math.sin(ALONG), Math.cos(ALONG))
/** The Earth turns once in 24 h less 4 min, and the station goes round about 15.5 times in that. */
const DRIFT = 1 / 15.5

/** From the Earth's own axes to those that turn with the orbit, `round` radians after the docking. */
function under(round: number) {
  const [u, node] = [ALONG + round, NODE - round * DRIFT]
  const at = (a: number) => new Vector3(Math.cos(a), Math.cos(TILT) * Math.sin(a), Math.sin(TILT) * Math.sin(a)).applyAxisAngle(new Vector3(0, 0, 1), node)
  const [down, ahead] = [at(u).negate(), at(u + Math.PI / 2)]
  return new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(ahead, down.clone().cross(ahead), down)).invert()
}

const NOISE = `
  float dice(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float lump(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(dice(i), dice(i + vec3(1, 0, 0)), f.x), mix(dice(i + vec3(0, 1, 0)), dice(i + vec3(1, 1, 0)), f.x), f.y),
      mix(mix(dice(i + vec3(0, 0, 1)), dice(i + vec3(1, 0, 1)), f.x), mix(dice(i + vec3(0, 1, 1)), dice(i + vec3(1, 1, 1)), f.x), f.y), f.z); }
  float lumps(vec3 p) { float sum = 0.0, size = 0.5; for (int i = 0; i < 7; i++) { sum += size * lump(p); p = p * 2.03 + 11.7; size *= 0.5; } return sum; }`

/** NASA's image of the ground, with invented clouds over it and blue air towards the horizon. */
function ground() {
  const m = new MeshBasicMaterial({ toneMapped: false })
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vUp; varying vec3 vFrom; varying float vLean;').replace('#include <project_vertex>', `#include <project_vertex>
      vUp = normalize(position); vLean = dot(normalize(normalMatrix * normal), normalize(-mvPosition.xyz));`).replace(' varying vec3 vFrom;', '')
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vUp; varying float vLean;${NOISE}`).replace('#include <map_fragment>', `#include <map_fragment>
      vec3 swirl = vUp * 9.0 + 1.6 * vec3(lumps(vUp * 7.0), lumps(vUp * 7.0 + 31.0), lumps(vUp * 7.0 + 57.0));
      float cloud = smoothstep(0.5, 0.78, lumps(swirl) * 0.72 + lumps(swirl * 7.0 + 5.0) * 0.32);
      diffuseColor.rgb = mix(diffuseColor.rgb * 1.25 + vec3(0.006, 0.014, 0.035), vec3(0.8, 0.84, 0.88), cloud * 0.9);
      diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.32, 0.53, 0.86), 0.03 + 0.7 * pow(1.0 - clamp(vLean, 0.0, 1.0), 4.5));`)
  }
  return m
}

/** Air seen edge on, thinning with height above the horizon. */
const air = (radius: number) => new ShaderMaterial({
  side: BackSide, transparent: true, depthWrite: false, blending: AdditiveBlending, uniforms: { radius: { value: radius } },
  vertexShader: `#include <common>
    #include <logdepthbuf_pars_vertex>
    varying vec3 vAt; varying vec3 vMiddle;
    void main() { vec4 mvPosition = modelViewMatrix * vec4(position, 1.0); vAt = mvPosition.xyz; vMiddle = modelViewMatrix[3].xyz; gl_Position = projectionMatrix * mvPosition;
    #include <logdepthbuf_vertex>
    }`,
  fragmentShader: `#include <common>
    #include <logdepthbuf_pars_fragment>
    uniform float radius; varying vec3 vAt; varying vec3 vMiddle;
    void main() {
    #include <logdepthbuf_fragment>
      float high = (length(cross(vMiddle / radius, normalize(vAt))) - 1.0) * radius;
      float thick = exp(-max(high, 0.0) / 14000.0);
      gl_FragColor = vec4(vec3(0.3, 0.55, 1.0) * thick * 0.9, 1.0);
    #include <colorspace_fragment>
    }`,
})

/** The Earth below a craft in orbit, the sun on it and the stars. The centre is along +z. */
export function Earth({ radius, orbit, round, on }: { radius: number; orbit: number; round: number; on: P }) {
  const map = useLoader(TextureLoader, image)
  const look = useMemo(() => {
    map.colorSpace = SRGBColorSpace
    map.anisotropy = 8
    return { ground: Object.assign(ground(), { map }), air: air(radius) }
  }, [map, radius])
  return <>
    <group position={[0, 0, orbit]} quaternion={under(round)}>
      {/* Made about y, and turned so that north is z and longitude 0 is x. */}
      <mesh rotation={[Math.PI / 2, 0, 0]} material={look.ground}><sphereGeometry args={[radius, 512, 256]} /></mesh>
      <mesh material={look.air} renderOrder={1}><sphereGeometry args={[radius + 1.2e5, 256, 128]} /></mesh>
    </group>
    <Stars />
    <Sun from={SUN} on={on} shaded reach={11} strength={4.2} />
    <Environment frames={1} resolution={128}><Surroundings /></Environment>
  </>
}

/** What the hull reflects: the bright Earth below, a black sky and the sun's glare. */
function Surroundings() {
  return <>
    <mesh scale={50}><sphereGeometry args={[1, 32, 16]} /><meshBasicMaterial color={new Color(0.012, 0.013, 0.016)} side={BackSide} /></mesh>
    <mesh position={[0, 0, 22]} rotation={[Math.PI, 0, 0]}><circleGeometry args={[42, 48]} /><meshBasicMaterial color={new Color(0.36, 0.47, 0.62)} /></mesh>
    <mesh position={SUN.clone().multiplyScalar(40)}><sphereGeometry args={[5, 24, 12]} /><meshBasicMaterial color={new Color(12, 11.8, 11.4)} /></mesh>
  </>
}
