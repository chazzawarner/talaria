import { Environment } from '@react-three/drei'
import { useLoader } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { BackSide, BufferAttribute, BufferGeometry, CanvasTexture, Color, type DirectionalLight, DodecahedronGeometry, DoubleSide, FileLoader, InstancedMesh, MeshStandardMaterial, Object3D, Quaternion, SRGBColorSpace, TextureLoader, Vector3 } from 'three'
import closeHeights from '../assets/blue_ghost_m1/close.i16?url'
import closeImage from '../assets/blue_ghost_m1/close.webp'
import midHeights from '../assets/blue_ghost_m1/mid.i16?url'
import midImage from '../assets/blue_ghost_m1/mid.webp'
import nearHeights from '../assets/blue_ghost_m1/near.i16?url'
import nearImage from '../assets/blue_ghost_m1/near.webp'
import wideHeights from '../assets/blue_ghost_m1/wide.i16?url'
import wideImage from '../assets/blue_ghost_m1/wide.webp'
import type { P } from '../scene'

/** Each patch: west, east, south and north edges in metres along the surface, posts each way, and the unit
 *  heights are stored in. `assets/sites/blue_ghost_m1/terrain.py` makes them. */
type Patch = { edges: [number, number, number, number]; posts: [number, number]; unit: number }
const square = (half: number, n: number, unit: number): Patch => ({ edges: [-half, half, -half, half], posts: [n, n], unit })
const PATCHES = [
  square(32, 257, 0.001), square(520, 347, 0.01), square(6144, 513, 0.1),
  { edges: [-559500, 139500, -139500, 139500], posts: [700, 280], unit: 1 } satisfies Patch,
]
const HEIGHTS = [closeHeights, nearHeights, midHeights, wideHeights]
const IMAGES = [closeImage, nearImage, midImage, wideImage]

/** From distances along the curved surface, and height, to the site's own flat axes. */
function place(east: number, north: number, height: number, radius: number): P {
  const [lon, lat, r] = [east / radius, north / radius, radius + height]
  // The last is r cos(lat) cos(lon) - radius, without losing the small difference of two large numbers.
  return [r * Math.cos(lat) * Math.sin(lon), r * Math.sin(lat), height - r * (2 * Math.sin(lat / 2) ** 2 + 2 * Math.cos(lat) * Math.sin(lon / 2) ** 2)]
}

function surface({ edges: [w, e, s, n], posts: [across, down], unit }: Patch, heights: Int16Array, radius: number, hole?: Patch, wideEdges = false) {
  const [dx, dy] = [(e - w) / (across - 1), (n - s) / (down - 1)]
  const at = new Float32Array(across * down * 3)
  const uv = new Float32Array(across * down * 2)
  // The widest image runs to the edge of its outer posts' cells; the others end at their outer posts.
  const pad = wideEdges ? 0.5 : 0
  for (let j = 0, i = 0; j < down; j++) for (let c = 0; c < across; c++, i++) {
    at.set(place(w + c * dx, n - j * dy, heights[i]! * unit, radius), i * 3)
    uv.set([(c + pad) / (across - 1 + 2 * pad), 1 - (j + pad) / (down - 1 + 2 * pad)], i * 2)
  }
  const index: number[] = []
  const inside = (x: number, y: number) => !!hole && x > hole.edges[0] + dx && x < hole.edges[1] - dx && y > hole.edges[2] + dy && y < hole.edges[3] - dy
  for (let j = 0; j < down - 1; j++) for (let c = 0; c < across - 1; c++) {
    // Left out where a finer patch covers it. One row stays under the edge, a little lower, so no gap shows.
    if (inside(w + (c + 0.5) * dx, n - (j + 0.5) * dy)) continue
    const a = j * across + c
    index.push(a, a + across, a + 1, a + 1, a + across, a + across + 1)
  }
  if (hole) for (let i = 0; i < across * down; i++) {
    const [x, y] = [w + (i % across) * dx, n - Math.floor(i / across) * dy]
    if (x > hole.edges[0] && x < hole.edges[1] && y > hole.edges[2] && y < hole.edges[3]) at[i * 3 + 2]! -= dx * 0.12
  }
  const g = new BufferGeometry()
  g.setAttribute('position', new BufferAttribute(at, 3))
  g.setAttribute('uv', new BufferAttribute(uv, 2))
  g.setIndex(index)
  // Shadows need normals, and nothing else here does: the light is already in the images.
  g.setAttribute('normal', new BufferAttribute(new Float32Array(at.length).map((_, i) => (i % 3 === 2 ? 1 : 0)), 3))
  return g
}

/** Eight degrees up and just south of east, as when it landed. */
const [UP, ROUND] = [(8 * Math.PI) / 180, (93 * Math.PI) / 180]
const SUN = new Vector3(Math.cos(UP) * Math.sin(ROUND), Math.cos(UP) * Math.cos(ROUND), Math.sin(UP))

/** The same numbers every time, so the stones never move. */
function chance(seed: number) {
  return () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 2 ** 32 }
}

/** Stones too small for the images to show. Invented, and kept clear of the pads. */
function stones(heights: Int16Array) {
  const next = chance(11)
  const shape = new DodecahedronGeometry(1, 1)
  const p = shape.attributes.position!
  const lumps = new Map<string, number>()
  for (let i = 0; i < p.count; i++) {
    const key = [p.getX(i), p.getY(i), p.getZ(i)].map((v) => v.toFixed(3)).join()
    if (!lumps.has(key)) lumps.set(key, 0.72 + 0.45 * next())
    const f = lumps.get(key)!
    p.setXYZ(i, p.getX(i) * f, p.getY(i) * f, p.getZ(i) * f)
  }
  shape.computeVertexNormals()
  const n = 900
  const all = new InstancedMesh(shape, new MeshStandardMaterial({ color: new Color(0.13, 0.127, 0.122), roughness: 1, flatShading: true }), n)
  const o = new Object3D()
  for (let i = 0; i < n; i++) {
    const [r, a] = [2.6 + 27 * Math.sqrt(next()), 2 * Math.PI * next()]
    const [x, y] = [r * Math.cos(a), r * Math.sin(a)]
    const size = Math.min(0.3, 0.02 * next() ** -0.55)
    const nearPad = Math.hypot(Math.abs(x) - 1.165, Math.abs(y) - 1.165) < 0.6
    const [c, j] = [Math.round((x + 32) * 4), Math.round((32 - y) * 4)]
    o.position.set(x, y, heights[j * 257 + c]! * 0.001 + size * 0.2)
    o.rotation.set(next() * 6, next() * 6, next() * 6)
    o.scale.set(size, size * (0.6 + 0.4 * next()), size * (0.5 + 0.3 * next())).multiplyScalar(nearPad ? 0 : 1)
    o.updateMatrix()
    all.setMatrixAt(i, o.matrix)
  }
  all.castShadow = true
  return all
}

/** The ground at Blue Ghost's landing site, the sun on it and the sky round it. */
export function Moon({ radius, craft, altitude, firing, k }: { radius: number; craft?: P; altitude: number; firing: number; k: number }) {
  const files = useLoader(FileLoader, HEIGHTS, (l) => { l.setResponseType('arraybuffer') }) as ArrayBuffer[]
  const images = useLoader(TextureLoader, IMAGES)
  const { patches, rocks } = useMemo(() => {
    for (const t of images) { t.colorSpace = SRGBColorSpace; t.anisotropy = 8 }
    const heights = files.map((f) => new Int16Array(f))
    return { patches: PATCHES.map((p, i) => surface(p, heights[i]!, radius, PATCHES[i - 1], i === 3)), rocks: stones(heights[0]!) }
  }, [files, images, radius])
  // Seen from high up the shadow is a speck, and the light would have to reach too far to cast it.
  const shaded = !!craft && altitude < 60
  return <>
    {patches.map((g, i) => <mesh key={i} geometry={g}><meshBasicMaterial map={images[i]} toneMapped={false} /></mesh>)}
    {patches.slice(0, 2).map((g, i) => <mesh key={i} geometry={g} receiveShadow renderOrder={1}><shadowMaterial opacity={0.86} polygonOffset polygonOffsetFactor={-1} polygonOffsetUnits={-1} /></mesh>)}
    <primitive object={rocks} />
    {craft && firing > 0 && altitude < DUST_FROM && <Dust at={craft} amount={firing * (1 - altitude / DUST_FROM) ** 1.5} k={k} />}
    <Stars />
    <Sun on={craft ?? [0, 0, 1]} shaded={shaded} />
    <Environment frames={1} resolution={128}><Surroundings /></Environment>
  </>
}

/** NASA's cameras under the lander first saw streaks of dust from about this height. */
const DUST_FROM = 18

/** Streaks blown outwards over the ground. How much, and where, is a guess: the run has no dust in it. */
function Dust({ at, amount, k }: { at: P; amount: number; k: number }) {
  const { fan, streaks } = useMemo(() => {
    const [around, out] = [96, 12]
    const points: number[] = []
    const uv: number[] = []
    const index: number[] = []
    for (let j = 0; j <= out; j++) for (let i = 0; i <= around; i++) {
      const [r, a] = [0.5 + 15 * (j / out) ** 1.4, (2 * Math.PI * i) / around]
      points.push(r * Math.cos(a), r * Math.sin(a), 0.06 + 0.035 * r)
      uv.push(i / around, j / out)
      if (j < out && i < around) { const n = j * (around + 1) + i; index.push(n, n + around + 1, n + 1, n + 1, n + around + 1, n + around + 2) }
    }
    const fan = new BufferGeometry()
    fan.setAttribute('position', new BufferAttribute(new Float32Array(points), 3))
    fan.setAttribute('uv', new BufferAttribute(new Float32Array(uv), 2))
    fan.setIndex(index)
    const c = Object.assign(document.createElement('canvas'), { width: 1024, height: 128 })
    const pen = c.getContext('2d')!
    const next = chance(3)
    for (let i = 0; i < 900; i++) {
      const [x, y, long] = [next() * 1024, next() * 90, 20 + next() * 70]
      const fade = pen.createLinearGradient(0, y, 0, y + long)
      fade.addColorStop(0, 'transparent')
      fade.addColorStop(0.4, `rgb(255 255 255 / ${0.05 + 0.16 * next()})`)
      fade.addColorStop(1, 'transparent')
      pen.fillStyle = fade
      pen.fillRect(x, y, 1 + next() * 5, long)
    }
    return { fan, streaks: new CanvasTexture(c) }
  }, [])
  const slope = RISES.map((v) => Math.atan(v))
  return <mesh geometry={fan} position={[at[0], at[1], at[0] * RISES[0]! + at[1] * RISES[1]!]} rotation={[slope[1]!, -slope[0]!, (k * 2.4) % (2 * Math.PI)]} renderOrder={6}>
    <meshBasicMaterial map={streaks} color={new Color(0.75, 0.73, 0.7)} transparent opacity={Math.min(1, amount * 1.3)} depthWrite={false} side={DoubleSide} />
  </mesh>
}
/** How the ground at the site slopes, as in the scenario. */
const RISES = [0.0135, 0.0249]

/** What the foil reflects: sunlit ground below, a black sky, and the sun's glare low in the east. */
function Surroundings() {
  const glare = useMemo(() => new Quaternion().setFromUnitVectors(new Vector3(0, 0, 1), SUN), [])
  return <>
    <mesh scale={50}><sphereGeometry args={[1, 32, 16, 0, 2 * Math.PI, 0, Math.PI]} /><meshBasicMaterial color={new Color(0.004, 0.004, 0.006)} side={BackSide} /></mesh>
    <mesh position={[0, 0, -4]}><circleGeometry args={[45, 48]} /><meshBasicMaterial color={new Color(0.85, 0.83, 0.8)} /></mesh>
    <mesh position={SUN.clone().multiplyScalar(40)} quaternion={glare}><sphereGeometry args={[5, 24, 12]} /><meshBasicMaterial color={new Color(14, 13.6, 13)} /></mesh>
  </>
}

/** The shadow box follows the craft, so a few metres of it get every pixel. */
function Sun({ on, shaded }: { on: P; shaded: boolean }) {
  const light = useRef<DirectionalLight>(null)
  const aim = useMemo(() => new Object3D(), [])
  aim.position.set(...on)
  aim.updateMatrixWorld()
  const from = new Vector3(...on).addScaledVector(SUN, 30)
  return <>
    <primitive object={aim} />
    <directionalLight ref={light} position={from} target={aim} intensity={5.5} color={new Color(1, 0.985, 0.96)} castShadow={shaded} shadow-mapSize={[4096, 4096]} shadow-radius={2} shadow-bias={-0.0004} shadow-normalBias={0.012}>
      <orthographicCamera attach="shadow-camera" args={[-3.6, 3.6, 3.6, -3.6, 1, 700]} />
    </directionalLight>
  </>
}

function Stars() {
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
