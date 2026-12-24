import { useState, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import './tokens.css'
import './components.css'
import './gallery.css'
import { Button, Empty, NumberInput, Readout, Select, Tag, TextInput, Verdict } from './components'
import { Icon, Logo } from './Icon'
import { setTheme, useTheme } from './theme'

const COLOURS: [string, string[]][] = [
  ['Surfaces', ['canvas', 'surface', 'raised', 'hover', 'line', 'grid']],
  ['Text', ['text', 'text-dim', 'text-faint', 'focus']],
  ['Status', ['pass', 'fail', 'fail-fill', 'fail-surface']],
  ['Data', ['axis-1', 'axis-2', 'axis-3', 'axis-4', 'scalar', 'flown', 'plan', 'limit', 'force', 'craft', 'craft-dark']],
]
const Part = ({ title, children }: { title: string; children: ReactNode }) => <section><h2>{title}</h2><div className="demo">{children}</div></section>

function Gallery() {
  const theme = useTheme()
  const [value, setValue] = useState('a')
  return (
    <main>
      <header><h1>Talaria Design System</h1><Button onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? 'Light' : 'Dark'}</Button></header>
      {COLOURS.map(([title, names]) => <Part key={title} title={title}>{names.map((n) => <figure key={n}><div style={{ background: `var(--${n})` }} /><figcaption>{n}</figcaption></figure>)}</Part>)}
      <Part title="Type">
        <span style={{ fontSize: 'var(--text-l)', fontWeight: 600 }}>Run Name, 15</span><span>Panel Text, 13</span><span style={{ fontSize: 'var(--text-s)' }}>Labels and Ticks, 12</span><span className="num">1234.50</span>
      </Part>
      <Part title="Verdict">
        <Verdict of={{ passed: true, reason: 'target reached' }} /><Verdict of={{ passed: false, reason: 'crashed' }} />
      </Part>
      <Part title="Controls">
        <Button kind="primary">Run</Button><Button>Play</Button><Button disabled>Play</Button>
        <div style={{ width: 200 }}><Select label="Scenario" value={value} onChange={setValue} options={[{ value: 'a', label: 'mars_descent' }, { value: 'b', label: 'blackmore2010_case1' }]} /></div>
        <TextInput label="Run Name" value="mars_descent" onChange={() => {}} />
        <div style={{ width: 110 }}><NumberInput label="Position East" prefix="East" value={300} onChange={() => {}} /></div>
      </Part>
      <Part title="Readout">
        <div style={{ width: 150 }}><Readout rows={[{ name: 'East', color: 'axis-1', value: '40.53' }, { name: 'North', color: 'axis-2', value: '-20.27' }, { name: 'Up', color: 'axis-3', value: '102.3' }]} /></div>
      </Part>
      <Part title="Icons">{(['play', 'pause', 'step-back', 'step-forward', 'plus', 'minus', 'arrows-out', 'arrow-loop', 'sidebar', 'tick', 'cross'] as const).map((n) => <Icon key={n} name={n} />)}<Logo /></Part>
      <Part title="Tag"><Tag>Calculated</Tag></Part>
      <Part title="Table">
        <table className="data" style={{ maxWidth: 460 }}><tbody>
          <tr className="fail"><td className="mark"><Icon name="cross" /></td><td>Flight: Terminal Velocity Error</td><td className="num">28.62</td><td className="num">≤ 0.5 m/s</td></tr>
          <tr><td className="mark"><Icon name="tick" /></td><td>Outside Glide Slope</td><td className="num">9.05e-11</td><td className="num">≤ 0.001 m</td></tr>
        </tbody></table>
      </Part>
      <Part title="Empty States">
        <div className="box"><Empty title="No Run Open">Choose one from the list, or run a scenario.</Empty></div><div className="box"><Empty fail title="No Checks Ran">Nothing shows that this run is sound, so it counts as failed.</Empty></div>
      </Part>
    </main>
  )
}
createRoot(document.getElementById('root')!).render(<Gallery />)
