import { useEffect } from 'react'
import './app.css'
import { Empty } from './design/components'
import { Icon, Logo } from './design/Icon'
import { setTheme } from './design/theme'
import { addPanel, arrange, Dock, type Kind } from './dock'
import { Campaign } from './panels/Campaign'
import { NewRun } from './panels/NewRun'
import { Playback } from './panels/Playback'
import { Result } from './panels/Result'
import { Runs } from './panels/Runs'
import { listen } from '@tauri-apps/api/event'
import { begin, changeSpeed, compose, jumpEvent, openRun, pickRun, refresh, seek, togglePlay, toggleSidebar, useStore } from './store'

const UNREADABLE = { passed: false, reason: 'record unreadable' }

export function App() {
  const record = useStore((s) => s.record)
  const campaign = useStore((s) => s.campaign)
  const error = useStore((s) => s.openError)
  const ready = useStore((s) => s.listing?.runs.length === 0 || !!s.listError)
  const sidebar = useStore((s) => s.sidebar)
  const composing = useStore((s) => s.composing)

  useEffect(() => {
    void begin()
    const focus = () => void refresh()
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('select, input, dialog') || e.metaKey || e.ctrlKey) return
      const { k, record: r } = useStore.getState()
      const n = r?.time.length ?? 0
      const to = { ArrowLeft: k - (e.shiftKey ? 50 : 1), ArrowRight: k + (e.shiftKey ? 50 : 1), Home: 0, End: n - 1 }[e.key]
      if (to !== undefined) { e.preventDefault(); seek(to) }
      else if (e.key === ' ' && !(e.target as HTMLElement).closest('button, summary')) { e.preventDefault(); togglePlay() }
    }
    const menu = listen<string>('menu', ({ payload: id }) => {
      if (id === 'new-run') compose(true)
      else if (id === 'open-run') void pickRun()
      else if (id === 'toggle-sidebar') toggleSidebar()
      else if (id === 'play') togglePlay()
      else if (id === 'faster') changeSpeed(1)
      else if (id === 'slower') changeSpeed(-1)
      else if (id === 'next-event') jumpEvent(1)
      else if (id === 'previous-event') jumpEvent(-1)
      else if (id === 'reset-layout') arrange()
      else if (id.startsWith('add-')) addPanel(id.slice(4) as Kind)
      else if (id.startsWith('theme-')) setTheme(id.slice(6) as 'system')
      else if (id.startsWith('run:')) void openRun(id.slice(4))
    })
    addEventListener('focus', focus)
    addEventListener('keydown', key)
    return () => { void menu.then((stop) => stop()); removeEventListener('focus', focus); removeEventListener('keydown', key) }
  }, [])

  return (
    <div className="app">
      <header className="bar" data-tauri-drag-region="deep">
        <button type="button" className="icon" aria-label={sidebar ? 'Hide Runs' : 'Show Runs'} title={sidebar ? 'Hide Runs' : 'Show Runs'} aria-expanded={sidebar} aria-controls="runs" onClick={toggleSidebar}><Icon name="sidebar" /></button>
        <h1>{record?.name ?? campaign?.name ?? 'Talaria'}</h1>
        {record ? <Result key={record.name + record.outcome} verdict={record.verdict} record={record} /> : error && <Result verdict={UNREADABLE} />}
      </header>
      <main>
        {sidebar && <Runs />}
        <div className="stage">
          <Dock />
          {campaign && <Campaign key={campaign.name + campaign.runs.length} campaign={campaign} />}
          {!record && !campaign && (error ? <Empty fail title="Record Unreadable">{error}</Empty> : ready && <Empty mark={<Logo />} title="No Run Open">Open a run to see its path, signals and checks.</Empty>)}
        </div>
      </main>
      {!!record?.time.length && <Playback record={record} />}
      {composing && <NewRun />}
    </div>
  )
}
