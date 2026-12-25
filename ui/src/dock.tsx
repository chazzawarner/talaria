import { DockviewReact, type DockviewApi, type DockviewReadyEvent, type IDockviewHeaderActionsProps, type IDockviewPanelHeaderProps, type IDockviewPanelProps } from 'dockview-react'
import 'dockview-react/dist/styles/dockview.css'
import { useRef, type ReactNode } from 'react'
import { Button, Empty } from './design/components'
import { Icon, Logo } from './design/Icon'
import { useTheme } from './design/theme'
import { Checks } from './panels/Checks'
import { CraftView } from './panels/CraftView'
import { Problem } from './panels/Problem'
import { Signals } from './panels/Signals'
import { Trajectory } from './panels/Trajectory'
import type { RunRecord } from './record'
import { useStore } from './store'

/** The arrangement belongs to the person: any panel can be moved, tabbed, split, repeated or closed.
 *  It is saved as they go. */
const LAYOUT = 'talaria.layout.3'
const KINDS = { trajectory: 'Trajectory', signals: 'Signals', checks: 'Checks', problem: 'Problem', craft: 'Craft' }
export type Kind = keyof typeof KINDS

let dock: DockviewApi | undefined
const save = () => {
  if (!dock) return
  localStorage.setItem(LAYOUT, JSON.stringify(dock.toJSON()))
  const on = (kind: Kind) => dock!.panels.find((p) => p.view.contentComponent === kind && p.api.isVisible)?.id
  useStore.setState({ failuresIn: on('checks') ?? on('trajectory') })
}

export function arrange() {
  if (!dock) return
  dock.clear()
  dock.addPanel({ id: 'signals', component: 'signals', title: 'Signals' })
  dock.addPanel({ id: 'trajectory', component: 'trajectory', title: 'Trajectory', position: { referencePanel: 'signals', direction: 'left' }, initialWidth: Math.round(dock.width * 0.5) })
  dock.addPanel({ id: 'checks', component: 'checks', title: 'Checks', position: { referencePanel: 'trajectory', direction: 'within' }, inactive: true })
  dock.addPanel({ id: 'problem', component: 'problem', title: 'Problem', position: { referencePanel: 'trajectory', direction: 'within' }, inactive: true })
  dock.addPanel({ id: 'craft', component: 'craft', title: 'Craft', position: { referencePanel: 'trajectory', direction: 'within' }, inactive: true })
}

/** Opens another panel as a tab beside the active one, ready to be dragged anywhere. A second Checks or
 *  Problem panel could only repeat the first, so that one is shown instead. */
export function addPanel(kind: Kind, group = dock?.activeGroup) {
  if (!dock) return
  const only = (kind === 'checks' || kind === 'problem') && dock.getPanel(kind)
  if (only) return only.api.setActive()
  let n = 1
  const id = () => (n === 1 ? kind : `${kind}-${n}`)
  while (dock.getPanel(id())) n++
  dock.addPanel({ id: id(), component: kind, title: n === 1 ? KINDS[kind] : `${KINDS[kind]} ${n}`, position: group && { referenceGroup: group } })
}

function WithRun({ children }: { children: (r: RunRecord) => ReactNode }) {
  const record = useStore((s) => s.record)
  return <div className="panel">{record && children(record)}</div>
}
const components = {
  trajectory: ({ api }: IDockviewPanelProps) => <WithRun>{(r) => <Trajectory record={r} panel={api.id} />}</WithRun>,
  problem: () => <WithRun>{(r) => <Problem record={r} />}</WithRun>,
  craft: () => <WithRun>{(r) => <CraftView record={r} />}</WithRun>,
  checks: () => <WithRun>{(r) => <Checks record={r} />}</WithRun>,
  signals: ({ api, params }: IDockviewPanelProps<{ choice?: Record<string, boolean> }>) =>
    <WithRun>{(r) => <Signals record={r} choice={params.choice ?? {}} onChoice={(choice) => { api.updateParameters({ choice }); save() }} />}</WithRun>,
}

function Tab({ api }: IDockviewPanelHeaderProps) {
  const checks = useStore((s) => s.record?.checks)
  return (
    <div className="tab" data-panel={api.id}>
      {api.title}
      {api.component === 'checks' && !!checks?.length && <span className="aside">{checks.filter((c) => c.passed).length} of {checks.length} Passed</span>}
      <button type="button" className="close" aria-label={`Close ${api.title}`} title="Close" onPointerDown={(e) => e.stopPropagation()} onClick={() => api.close()}>×</button>
    </div>
  )
}

function Actions({ containerApi, group }: IDockviewHeaderActionsProps) {
  const menu = useRef<HTMLDivElement>(null)
  const open = (at: DOMRect) => {
    const m = menu.current!
    m.showPopover()
    m.style.top = `${at.bottom + 2}px`
    m.style.left = `${Math.max(4, at.right - m.offsetWidth)}px`
  }
  return (
    <div className="actions-right">
      <button type="button" className="icon" aria-label="Add Panel" title="Add Panel" onClick={(e) => open(e.currentTarget.getBoundingClientRect())}><Icon name="plus" /></button>
      <button type="button" className="icon" aria-label="Expand or Restore" title="Expand or Restore" onClick={() => (containerApi.hasMaximizedGroup() ? containerApi.exitMaximizedGroup() : group.api.maximize())}><Icon name="arrows-out" /></button>
      <div ref={menu} popover="auto" className="menu" role="menu" aria-label="Add Panel">
        {(Object.keys(KINDS) as Kind[]).map((k) => <button type="button" role="menuitem" key={k} onClick={() => { menu.current!.hidePopover(); addPanel(k, group) }}>{KINDS[k]}</button>)}
      </div>
    </div>
  )
}

const NoPanels = () => <Empty mark={<Logo />} title="No Panels Open"><Button onClick={arrange}>Reset Layout</Button></Empty>

export function Dock() {
  const theme = useTheme()
  const ready = ({ api }: DockviewReadyEvent) => {
    dock = api
    try { api.fromJSON(JSON.parse(localStorage.getItem(LAYOUT)!)) } catch { arrange() }
    for (const p of api.panels) if (/^checks-\d/.test(p.id)) p.api.close() // Kept by older layouts.
    api.onDidLayoutChange(save)
    api.onDidActivePanelChange(save)
    save()
  }
  // Tauri takes the browser's own drag and drop for files, so panels are dragged with pointer events.
  return <DockviewReact className="dock" theme={{ name: 'talaria', className: 'dock', colorScheme: theme }} dndStrategy="pointer" components={components} defaultTabComponent={Tab} rightHeaderActionsComponent={Actions} watermarkComponent={NoPanels} onReady={ready} />
}
