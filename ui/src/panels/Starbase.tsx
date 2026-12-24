import { Environment, useGLTF } from '@react-three/drei'
import { useLoader } from '@react-three/fiber'
import { useMemo } from 'react'
import { BackSide, Color, type Mesh, MeshBasicMaterial, ShaderMaterial, SRGBColorSpace, type Texture, TextureLoader, Vector3 } from 'three'
import mid from '../assets/starship_flight15/mid.webp'
import near from '../assets/starship_flight15/near.webp'
import tower from '../assets/starship_flight15/starbase.glb?url'
import wide from '../assets/starship_flight15/wide.webp'
import type { P } from '../scene'
import { Sun } from './Sky'

const deg = Math.PI / 180
/** Half the width of each image, in metres. `assets/sites/starbase/ground.py` cuts them. */
const IMAGES: [string, number][] = [[wide, 60000], [mid, 3500], [near, 512]]
/** Where the sun was for the closest image, from the tower's shadow in it, so that shadow is the drawn tower's own. */
const SUN = new Vector3(Math.cos(31.7 * deg) * Math.sin(120.8 * deg), Math.cos(31.7 * deg) * Math.cos(120.8 * deg), Math.sin(31.7 * deg))
const [HAZE, BLUE] = [new Color(0.62, 0.72, 0.82), new Color(0.2, 0.38, 0.68)]
/** What the model was built for. The app moves the arms and pads if the scenario puts them elsewhere. */
const BUILT = { rail: 129, along: 24 }
/** The first tower, east and north of the second, from OpenStreetMap. How its arms stand is not known, so they are left out. */
const FIRST: P = [333, -102, 0]

/** A clear sky, paler towards the horizon. */
const heavens = () => new ShaderMaterial({
  side: BackSide, depthWrite: false, uniforms: { low: { value: HAZE }, high: { value: BLUE }, sun: { value: SUN } },
  vertexShader: `#include <common>
    #include <logdepthbuf_pars_vertex>
    varying vec3 vWay; void main() { vWay = position; vec4 mvPosition = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mvPosition;
    #include <logdepthbuf_vertex>
    }`,
  fragmentShader: `#include <common>
    #include <logdepthbuf_pars_fragment>
    uniform vec3 low, high, sun; varying vec3 vWay;
    void main() {
    #include <logdepthbuf_fragment>
      vec3 way = normalize(vWay); float up = max(way.z, 0.0);
      vec3 sky = mix(low, high, 1.0 - exp(-4.0 * up)) + vec3(1.0, 0.9, 0.75) * 0.25 * pow(max(dot(way, sun), 0.0), 24.0);
      gl_FragColor = vec4(sky, 1.0);
    #include <colorspace_fragment>
    }`,
})

/** An image that fades out at its edges, over the coarser one below it. */
function faded(map: Texture) {
  const m = new MeshBasicMaterial({ map, toneMapped: false, transparent: true, depthWrite: false })
  m.onBeforeCompile = (s) => { s.fragmentShader = s.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
      vec2 inside = min(vMapUv, 1.0 - vMapUv); diffuseColor.a *= smoothstep(0.0, 0.08, min(inside.x, inside.y));`) }
  return m
}

/** The tower and the ground round it. `give` is how far each arm's pad is pushed down. */
export function Starbase({ bearing, rail, along, give, on }: { bearing: number; rail: number; along: number; give: number[]; on: P }) {
  const images = useLoader(TextureLoader, IMAGES.map(([file]) => file))
  const { scene } = useGLTF(tower, false, false)
  const look = useMemo(() => {
    const model = scene.clone(true)
    model.traverse((o) => { o.castShadow = o.receiveShadow = (o as Mesh).isMesh })
    const part = (name: string) => model.getObjectByName(name)!
    return {
      model, arms: part('arms'), rails: [part('rail_0'), part('rail_1')], mount: part('mount'), first: scene.getObjectByName('tower')!.clone(true), sky: heavens(),
      ground: images.map((map) => { map.colorSpace = SRGBColorSpace; map.anisotropy = 16; return faded(map) }),
    }
  }, [scene, images])
  look.arms.position.set(0, 0, rail - BUILT.rail)
  look.mount.position.set(along - BUILT.along, 0, 0)
  look.rails.forEach((r, i) => r.position.set(along - BUILT.along, 0, rail - BUILT.rail - (give[i] ?? 0)))
  return <>
    <fogExp2 attach="fog" args={[HAZE, 1 / 38000]} />
    <mesh material={look.sky} renderOrder={-10} position={on}><sphereGeometry args={[4e5, 48, 32]} /></mesh>
    {IMAGES.map(([file, half], i) => <mesh key={file} position={[0, 0, (i - 2) * 0.6]} material={look.ground[i]} renderOrder={i - 9}><planeGeometry args={[2 * half, 2 * half]} /></mesh>)}
    {/* The sea and the land beyond the images are only haze. */}
    <mesh position={[0, 0, -30]} renderOrder={-9.5}><circleGeometry args={[3.9e5, 64]} /><meshBasicMaterial color={new Color(0.12, 0.2, 0.24)} /></mesh>
    <group rotation={[0, 0, (90 - bearing) * deg]}><primitive object={look.model} /></group>
    <group position={FIRST}><primitive object={look.first} /></group>
    <Sun from={SUN} on={on} shaded reach={58} strength={4} away={300} />
    <Environment frames={1} resolution={128}><Surroundings /></Environment>
  </>
}

/** What the steel reflects: sky, sun and the flat land. */
function Surroundings() {
  const sky = useMemo(heavens, [])
  return <>
    <mesh scale={50} material={sky}><sphereGeometry args={[1, 32, 16]} /></mesh>
    <mesh position={[0, 0, -3]}><circleGeometry args={[49, 48]} /><meshBasicMaterial color={new Color(0.2, 0.19, 0.14)} /></mesh>
    <mesh position={SUN.clone().multiplyScalar(40)}><sphereGeometry args={[3, 24, 12]} /><meshBasicMaterial color={new Color(16, 15, 13.5)} /></mesh>
  </>
}
