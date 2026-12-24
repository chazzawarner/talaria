import { OrbitControls } from '@react-three/drei'
import { Canvas } from '@react-three/fiber'
import { useMemo, useState } from 'react'
import { Button, Empty, Tag } from '../design/components'
import { token, useTheme } from '../design/theme'
import { grouped, useDescription } from '../describe'
import { precise, quantity, titled } from '../format'
import type { RunRecord } from '../record'
import { sceneOf, type Craft as Body } from '../scene'
import { useStore } from '../store'
import { label, naming } from '../units'
import { Look } from './Craft'
import { NoWebGL } from './Trajectory'

/** One craft up close, in its own axes, with its moving parts as they were at the time on show. */
function Model({ craft: c }: { craft: Body }) {
  const k = useStore((s) => s.k)
  const theme = useTheme()
  const [a, b] = c.spine
  const long = Math.max(c.tall, 1)
  const floor = c.shape.kind === 'port' ? -c.shape.radius : Math.min(a[2], b[2])
  const squares = Math.ceil(long * 1.5) * 2
  return (
    <NoWebGL>
      <Canvas key={theme + c.label} flat frameloop="demand" dpr={[1, 2]} camera={{ fov: 30, up: [0, 0, 1], position: [long * 2, -long * 3, long * 1.4], near: long / 100, far: long * 60 }}>
        <ambientLight intensity={1.3} /><directionalLight position={[-1, -2, 3]} intensity={2.4} />
        <gridHelper args={[squares, squares, token('line'), token('grid')]} rotation={[Math.PI / 2, 0, 0]} position={[0, 0, floor]} />
        <Look shape={c.shape} k={k} push={c.push?.(k)} />
        <OrbitControls enableDamping={false} enablePan={false} target={[0, 0, (a[2] + b[2]) / 2]} minDistance={long * 1.2} maxDistance={long * 12} />
      </Canvas>
    </NoWebGL>
  )
}

const CALCULATED: Record<string, string> = { delta_v_m_s: 'Velocity It Can Change' }

export function CraftView({ record: r }: { record: RunRecord }) {
  const { is, error } = useDescription(r)
  const scene = useMemo(() => sceneOf(r), [r])
  const [chosen, choose] = useState('')
  const craft = scene?.craft.find((c) => c.label === chosen) ?? scene?.craft[0]
  const stated = is?.craft.some((c) => c.values.some((v) => v.source))
  const sizeless = !craft || craft.shape.kind === 'point'
  const unsized = <Empty title="No Shape Recorded">The run does not say how big the craft is, so it is not drawn.</Empty>
  if (sizeless && is && !is.craft.some((c) => c.values.length) && !Object.keys(is.calculated).length) return unsized
  if (!craft && error) return <Empty title="Could Not Describe This Run">{error}</Empty>
  return (
    <div className="craft-view">
      <div className="model">
        {sizeless ? unsized : <Model craft={craft} />}
        {!sizeless && <ul className="legend"><li>Squares of 1 m</li></ul>}
        {(scene?.craft.length ?? 0) > 1 && (
          <div className="views" role="group" aria-label="Craft"><div>
            {scene!.craft.map((c) => <Button key={c.label} aria-pressed={c === craft} onClick={() => choose(c.label)}>{c.label}</Button>)}
          </div></div>
        )}
      </div>
      <div className="scroll">
        {is && !stated && <p className="dim stated">Sources Not Stated</p>}
        <table className="data" aria-label="Craft">
          {is?.craft.flatMap((c) => grouped(c.values).map(([part, rows]) => (
            <tbody key={c.name + part}>
              <tr><th colSpan={3}>{is.craft.length > 1 || !part ? `${label(c.name)} ${part}` : part}</th></tr>
              {rows.map((v) => {
                const [kind, why] = [v.source?.split(':')[0], v.source?.replace(/^\w+:? ?/, '')]
                return (
                  <tr key={v.path} title={v.path}>
                    <td>{v.label}</td>
                    <td className="num">{quantity(v.value, v.unit)}</td>
                    <td>{kind ? <Tag title={why || undefined}>{titled(kind)}</Tag> : stated && <span className="dim">Not Stated</span>}</td>
                  </tr>
                )
              })}
            </tbody>
          )))}
          {is && Object.keys(is.calculated).length > 0 && (
            <tbody>
              <tr><th colSpan={3}>Calculated</th></tr>
              {Object.entries(is.calculated).map(([key, value]) => {
                const { label: name, unit } = naming(key)
                return <tr key={key}><td>{CALCULATED[key] ?? name}</td><td className="num">{precise(value)} {unit}</td><td /></tr>
              })}
            </tbody>
          )}
        </table>
        {error && <p className="dim">{error}</p>}
      </div>
    </div>
  )
}
