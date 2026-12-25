import { useMemo } from 'react'
import { BufferAttribute, BufferGeometry, CanvasTexture, type Color, DodecahedronGeometry, DoubleSide, InstancedMesh, MeshStandardMaterial, Object3D } from 'three'
import type { P } from '../scene'
import { chance } from './Sky'

/** Each patch: west, east, south and north edges in metres along the surface, posts each way, and the unit
 *  heights are stored in. A script beside each site makes them. */
export type Patch = { edges: [number, number, number, number]; posts: [number, number]; unit: number }
export const square = (half: number, n: number, unit: number): Patch => ({ edges: [-half, half, -half, half], posts: [n, n], unit })

/** From distances along the curved surface, and height, to the site's own flat axes. */
function place(east: number, north: number, height: number, radius: number): P {
  const [lon, lat, r] = [east / radius, north / radius, radius + height]
  // The last is r cos(lat) cos(lon) - radius, without losing the small difference of two large numbers.
  return [r * Math.cos(lat) * Math.sin(lon), r * Math.sin(lat), height - r * (2 * Math.sin(lat / 2) ** 2 + 2 * Math.cos(lat) * Math.sin(lon / 2) ** 2)]
}

export function surface({ edges: [w, e, s, n], posts: [across, down], unit }: Patch, heights: Int16Array, radius: number, hole?: Patch, wideEdges = false) {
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

/** Stones too small for the images to show. Invented, and kept clear of whatever stands there. The heights are those of `square(32, 257, 0.001)`. */
export function stones(heights: Int16Array, color: Color, clear: (x: number, y: number) => boolean) {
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
  const all = new InstancedMesh(shape, new MeshStandardMaterial({ color, roughness: 1, flatShading: true }), n)
  const o = new Object3D()
  for (let i = 0; i < n; i++) {
    const [r, a] = [2.6 + 27 * Math.sqrt(next()), 2 * Math.PI * next()]
    const [x, y] = [r * Math.cos(a), r * Math.sin(a)]
    const size = Math.min(0.3, 0.02 * next() ** -0.55)
    const [c, j] = [Math.round((x + 32) * 4), Math.round((32 - y) * 4)]
    o.position.set(x, y, heights[j * 257 + c]! * 0.001 + size * 0.2)
    o.rotation.set(next() * 6, next() * 6, next() * 6)
    o.scale.set(size, size * (0.6 + 0.4 * next()), size * (0.5 + 0.3 * next())).multiplyScalar(clear(x, y) ? 0 : 1)
    o.updateMatrix()
    all.setMatrixAt(i, o.matrix)
  }
  all.castShadow = true
  return all
}

/** Streaks blown outwards over the ground. How much, and where, is a guess: the run has no dust in it. */
export function Dust({ at, amount, k, rises, color }: { at: P; amount: number; k: number; /** How the ground climbs to the east and to the north. */ rises: [number, number]; color: Color }) {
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
  const slope = rises.map((v) => Math.atan(v))
  return <mesh geometry={fan} position={[at[0], at[1], at[0] * rises[0] + at[1] * rises[1]]} rotation={[slope[1]!, -slope[0]!, (k * 2.4) % (2 * Math.PI)]} renderOrder={6}>
    <meshBasicMaterial map={streaks} color={color} transparent opacity={Math.min(1, amount * 1.3)} depthWrite={false} side={DoubleSide} />
  </mesh>
}
