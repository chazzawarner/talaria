import { useLayoutEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Icon } from './Icon'
import type { Verdict as V } from '../record'

export function Button({ kind, className = '', ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: 'primary' }) {
  return <button type="button" className={`btn ${kind ?? ''} ${className}`} {...rest} />
}

export function Select({ label, value, options, onChange }: {
  label: string; value: string; options: { value: string; label: string }[]; onChange: (v: string) => void
}) {
  return (
    <label className="field">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  )
}

/** Marks the box invalid with our own wording; the form decides where to show it. */
function useProblem(problem: string) {
  const box = useRef<HTMLInputElement>(null)
  useLayoutEffect(() => box.current!.setCustomValidity(problem), [problem])
  return box
}

export function TextInput({ label, value, onChange, problem = '' }: { label: string; value: string; onChange: (v: string) => void; problem?: string }) {
  return <label className="field">{label}<input ref={useProblem(problem)} type="text" spellCheck={false} autoCapitalize="off" autoCorrect="off" value={value} onChange={(e) => onChange(e.target.value)} /></label>
}

/** Null is an empty box. Scrolling past a focused box must not change it, so the wheel lets go of it. */
export function NumberInput({ label, prefix, value, onChange, placeholder, problem = '' }: {
  label: string; prefix?: string; value: number | null; onChange: (v: number | null) => void; placeholder?: string; problem?: string
}) {
  return (
    <label className="number">
      {prefix && <span>{prefix}</span>}
      <input ref={useProblem(problem)} type="number" step="any" aria-label={label} placeholder={placeholder} value={value ?? ''} onWheel={(e) => e.currentTarget.blur()} onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))} />
    </label>
  )
}

/** A small fact about a value, set apart from the value and its name. */
export const Tag = ({ children, title }: { children: ReactNode; title?: string }) => <span className="tag" title={title}>{children}</span>

/** The only way any panel states whether a run passed. */
export function Verdict({ of, quiet }: { of: V; quiet?: boolean }) {
  return (
    <span className={`verdict ${of.passed ? 'pass' : 'fail'} ${quiet ? 'quiet' : ''}`}>
      <Icon name={of.passed ? 'tick' : 'cross'} />
      {of.passed ? 'Passed' : 'Failed'}
    </span>
  )
}

export function Empty({ title, children, fail, mark }: { title: string; mark?: ReactNode; children?: ReactNode; fail?: boolean }) {
  return <div className={`empty ${fail ? 'fail' : ''}`}>{mark}<strong>{title}</strong>{children && <p>{children}</p>}</div>
}

export function Readout({ rows }: { rows: { name: ReactNode; color?: string; value: string }[] }) {
  return (
    <div className="readout">
      {rows.map((r, i) => (
        <div key={i}>
          {r.color && <i className="key" style={{ background: `var(--${r.color})` }} />}
          <span className="dim">{r.name}</span>
          <span className="num">{r.value}</span>
        </div>
      ))}
    </div>
  )
}
