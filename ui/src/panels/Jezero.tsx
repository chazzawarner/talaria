import { Environment } from '@react-three/drei'
import { useLoader } from '@react-three/fiber'
import { useMemo } from 'react'
import { Color, FileLoader, SRGBColorSpace, TextureLoader, Vector3 } from 'three'
import closeHeights from '../assets/perseverance/close.i16?url'
import closeImage from '../assets/perseverance/close.webp'
import midHeights from '../assets/perseverance/mid.i16?url'
import midImage from '../assets/perseverance/mid.webp'
import nearHeights from '../assets/perseverance/near.i16?url'
import nearImage from '../assets/perseverance/near.webp'
import type { P } from '../scene'
import { Dust, square, stones, surface } from './Land'
import { clear, Sun } from './Sky'

const deg = Math.PI / 180
/** From the site's centre, its images' and heights' half widths in metres. `assets/sites/jezero/ground.py` makes them. */
const PATCHES = [square(32, 257, 0.001), square(480, 321, 0.01), square(13800, 401, 0.1)]
const HEIGHTS = [closeHeights, nearHeights, midHeights]
const IMAGES = [closeImage, nearImage, midImage]
/** Where it was at the landing, in the middle of the afternoon. `assets/sites/jezero/README.md` says how it was found. */
const SUN = new Vector3(Math.cos(39.5 * deg) * Math.sin(257.4 * deg), Math.cos(39.5 * deg) * Math.cos(257.4 * deg), Math.sin(39.5 * deg))
/** Dust in the air makes the sky tan, and bluish round the sun. */
const [HAZE, HIGH, GLOW] = [new Color(0.62, 0.45, 0.3), new Color(0.36, 0.25, 0.165), new Color(0.2, 0.26, 0.32)]
const [DUST, STONE] = [new Color(0.95, 0.74, 0.54), new Color(0.2, 0.125, 0.08)]
/** The ground falls 1.2 degrees towards 40 degrees from north, as in the scenario. */
const RISES: [number, number] = [-Math.tan(1.2 * deg) * Math.sin(40 * deg), -Math.tan(1.2 * deg) * Math.cos(40 * deg)]
/** The height from which the engines are drawn raising dust. */
const DUST_FROM = 40

/** The ground at Perseverance's landing site under a dusty sky. `on` is what the shadows are sharpest round. */
export function Jezero({ radius, stage, firing, k, on }: { radius: number; stage: P; firing: number; k: number; on: P }) {
  const files = useLoader(FileLoader, HEIGHTS, (l) => { l.setResponseType('arraybuffer') }) as ArrayBuffer[]
  const images = useLoader(TextureLoader, IMAGES)
  const { patches, rocks, sky } = useMemo(() => {
    for (const t of images) { t.colorSpace = SRGBColorSpace; t.anisotropy = 8 }
    const heights = files.map((f) => new Int16Array(f))
    // None nearer than the rover's wheels reach.
    return { patches: PATCHES.map((p, i) => surface(p, heights[i]!, radius, PATCHES[i - 1])), rocks: stones(heights[0]!, STONE, () => false), sky: clear(HAZE, HIGH, SUN, GLOW) }
  }, [files, images, radius])
  const high = stage[2]
  return <>
    <fogExp2 attach="fog" args={[HAZE, 1 / 9000]} />
    <mesh material={sky} renderOrder={-10} position={on}><sphereGeometry args={[4e5, 48, 32]} /></mesh>
    {/* The land beyond the images is only haze. */}
    <mesh position={[0, 0, -400]} renderOrder={-9}><circleGeometry args={[3.9e5, 64]} /><meshBasicMaterial color={HAZE} /></mesh>
    {patches.map((g, i) => <mesh key={i} geometry={g}><meshBasicMaterial map={images[i]} toneMapped={false} /></mesh>)}
    {patches.slice(0, 2).map((g, i) => <mesh key={i} geometry={g} receiveShadow renderOrder={1}><shadowMaterial opacity={0.6} polygonOffset polygonOffsetFactor={-1} polygonOffsetUnits={-1} /></mesh>)}
    <primitive object={rocks} />
    {firing > 0 && high < DUST_FROM && <Dust at={stage} amount={2 * firing * (1 - high / DUST_FROM) ** 1.2} k={k} rises={RISES} color={DUST} />}
    <Sun from={SUN} on={on} shaded={high < 300} reach={9} strength={3.6} away={60} />
    <Environment frames={1} resolution={128}><Surroundings /></Environment>
  </>
}

/** What the foil and white paint reflect: tan sky, sun and red ground. */
function Surroundings() {
  const sky = useMemo(() => clear(HAZE, HIGH, SUN, GLOW), [])
  return <>
    <mesh scale={50} material={sky}><sphereGeometry args={[1, 32, 16]} /></mesh>
    <mesh position={[0, 0, -4]}><circleGeometry args={[49, 48]} /><meshBasicMaterial color={new Color(0.3, 0.17, 0.1)} /></mesh>
    <mesh position={SUN.clone().multiplyScalar(40)}><sphereGeometry args={[3, 24, 12]} /><meshBasicMaterial color={new Color(12, 11, 9.5)} /></mesh>
  </>
}
