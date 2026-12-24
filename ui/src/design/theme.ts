import { useSyncExternalStore } from 'react'

export type Theme = 'dark' | 'light'
const KEY = 'talaria.theme'
const system = matchMedia('(prefers-color-scheme: dark)')
const listeners = new Set<() => void>()

const chosen = () => localStorage.getItem(KEY) as Theme | null
const current = () => document.documentElement.dataset.theme as Theme

function apply() {
  document.documentElement.dataset.theme = chosen() ?? (system.matches ? 'dark' : 'light')
  listeners.forEach((f) => f())
}
system.addEventListener('change', apply)
apply()

export function setTheme(theme: Theme | 'system') {
  if (theme === 'system') localStorage.removeItem(KEY)
  else localStorage.setItem(KEY, theme)
  apply()
}

export function useTheme(): Theme {
  return useSyncExternalStore((f) => (listeners.add(f), () => listeners.delete(f)), current)
}

/** The current value of a design token, for canvas and WebGL, which cannot read CSS variables. */
export const token = (name: string, within: Element = document.documentElement) =>
  getComputedStyle(within).getPropertyValue(`--${name}`).trim()
