import { Environment } from '@react-three/drei'
import { useLoader } from '@react-three/fiber'
import { useMemo } from 'react'
import { BackSide, Color, FileLoader, Quaternion, SRGBColorSpace, TextureLoader, Vector3 } from 'three'
import closeHeights from '../assets/blue_ghost_m1/close.i16?url'
import closeImage from '../assets/blue_ghost_m1/close.webp'
import midHeights from '../assets/blue_ghost_m1/mid.i16?url'
import midImage from '../assets/blue_ghost_m1/mid.webp'
import nearHeights from '../assets/blue_ghost_m1/near.i16?url'
import nearImage from '../assets/blue_ghost_m1/near.webp'
import wideHeights from '../assets/blue_ghost_m1/wide.i16?url'
import wideImage from '../assets/blue_ghost_m1/wide.webp'
import type { P } from '../scene'
import { Dust, type Patch, square, stones, surface } from './Land'
import { Stars, Sun } from './Sky'

const PATCHES = [
  square(32, 257, 0.001), square(520, 347, 0.01), square(6144, 513, 0.1),
  { edges: [-559500, 139500, -139500, 139500], posts: [700, 280], unit: 1 } satisfies Patch,
]
const HEIGHTS = [closeHeights, nearHeights, midHeights, wideHeights]
const IMAGES = [closeImage, nearImage, midImage, wideImage]

/** Eight degrees up and just south of east, as when it landed. */
const [UP, ROUND] = [(8 * Math.PI) / 180, (93 * Math.PI) / 180]
const SUN = new Vector3(Math.cos(UP) * Math.sin(ROUND), Math.cos(UP) * Math.cos(ROUND), Math.sin(UP))

/** The ground at Blue Ghost's landing site, the sun on it and the sky round it. */
export function Moon({ radius, craft, altitude, firing, k }: { radius: number; craft?: P; altitude: number; firing: number; k: number }) {
  const files = useLoader(FileLoader, HEIGHTS, (l) => { l.setResponseType('arraybuffer') }) as ArrayBuffer[]
  const images = useLoader(TextureLoader, IMAGES)
  const { patches, rocks } = useMemo(() => {
    for (const t of images) { t.colorSpace = SRGBColorSpace; t.anisotropy = 8 }
    const heights = files.map((f) => new Int16Array(f))
    return { patches: PATCHES.map((p, i) => surface(p, heights[i]!, radius, PATCHES[i - 1], i === 3)), rocks: stones(heights[0]!, new Color(0.13, 0.127, 0.122), nearPad) }
  }, [files, images, radius])
  // Seen from high up the shadow is a speck, and the light would have to reach too far to cast it.
  const shaded = !!craft && altitude < 60
  return <>
    {patches.map((g, i) => <mesh key={i} geometry={g}><meshBasicMaterial map={images[i]} toneMapped={false} /></mesh>)}
    {patches.slice(0, 2).map((g, i) => <mesh key={i} geometry={g} receiveShadow renderOrder={1}><shadowMaterial opacity={0.86} polygonOffset polygonOffsetFactor={-1} polygonOffsetUnits={-1} /></mesh>)}
    <primitive object={rocks} />
    {craft && firing > 0 && altitude < DUST_FROM && <Dust at={craft} amount={firing * (1 - altitude / DUST_FROM) ** 1.5} k={k} rises={RISES} color={DUST} />}
    <Stars />
    <Sun from={SUN} on={craft ?? [0, 0, 1]} shaded={shaded} reach={3.6} />
    <Environment frames={1} resolution={128}><Surroundings /></Environment>
  </>
}

/** NASA's cameras under the lander first saw streaks of dust from about this height. */
const DUST_FROM = 18

/** How the ground at the site slopes, as in the scenario. */
const RISES: [number, number] = [0.0135, 0.0249]
const DUST = new Color(0.75, 0.73, 0.7)
const nearPad = (x: number, y: number) => Math.hypot(Math.abs(x) - 1.165, Math.abs(y) - 1.165) < 0.6

/** What the foil reflects: sunlit ground below, a black sky, and the sun's glare low in the east. */
function Surroundings() {
  const glare = useMemo(() => new Quaternion().setFromUnitVectors(new Vector3(0, 0, 1), SUN), [])
  return <>
    <mesh scale={50}><sphereGeometry args={[1, 32, 16, 0, 2 * Math.PI, 0, Math.PI]} /><meshBasicMaterial color={new Color(0.004, 0.004, 0.006)} side={BackSide} /></mesh>
    <mesh position={[0, 0, -4]}><circleGeometry args={[45, 48]} /><meshBasicMaterial color={new Color(0.85, 0.83, 0.8)} /></mesh>
    <mesh position={SUN.clone().multiplyScalar(40)} quaternion={glare}><sphereGeometry args={[5, 24, 12]} /><meshBasicMaterial color={new Color(14, 13.6, 13)} /></mesh>
  </>
}
